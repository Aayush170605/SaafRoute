package main

import (
	"context"
	"encoding/json"
	"math/rand/v2"
	"net"
	"strconv"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/alicebob/miniredis/v2"
	"github.com/redis/go-redis/v9"
	"github.com/twmb/franz-go/pkg/kfake"
	"github.com/twmb/franz-go/pkg/kgo"

	pb "github.com/Aayush170605/SaafRoute/proto/routingpb"
	"github.com/Aayush170605/SaafRoute/services/routing/costs"
	"github.com/Aayush170605/SaafRoute/services/routing/feed"
	"github.com/Aayush170605/SaafRoute/services/routing/pool"
	"github.com/Aayush170605/SaafRoute/services/routing/routes"
	"github.com/Aayush170605/SaafRoute/services/routing/server"
	"github.com/Aayush170605/SaafRoute/services/routing/testmap"
)

// pretendKafka runs in memory, on a port of its own.
func pretendKafka(t *testing.T, port int) *kfake.Cluster {
	t.Helper()
	k, err := kfake.NewCluster(kfake.NumBrokers(1), kfake.Ports(port), kfake.SeedTopics(1, feed.Topic))
	if err != nil {
		t.Fatal(err)
	}
	return k
}

func freePort(t *testing.T) int {
	t.Helper()
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	return l.Addr().(*net.TCPAddr).Port
}

func say(t *testing.T, brokers []string, version int64) {
	t.Helper()
	kafka, err := kgo.NewClient(kgo.SeedBrokers(brokers...))
	if err != nil {
		t.Fatal(err)
	}
	defer kafka.Close()
	value, _ := json.Marshal(map[string]any{"id": "x", "topic": feed.Topic, "made": time.Now().UTC(), "data": map[string]any{"version": version}})
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := kafka.ProduceSync(ctx, &kgo.Record{Topic: feed.Topic, Value: value}).FirstErr(); err != nil {
		t.Fatal(err)
	}
}

// The heart of CP-18: costs change while people ask for routes, and nobody notices.
func TestCostsChangeDuringRequestsAndNoRequestFails(t *testing.T) {
	g, cache := testmap.Load(t), miniredis.RunT(t)
	put := func(version int64) {
		cache.Set(redisKey, string(testmap.Costs(t, g, version)))
		cache.Set(redisKey+":version", strconv.FormatInt(version, 10))
	}
	put(1)
	kafka := pretendKafka(t, freePort(t))
	defer kafka.Close()
	from, store := source{redis: redis.NewClient(&redis.Options{Addr: cache.Addr()})}, &costs.Store{}
	ctx, stop := context.WithCancel(context.Background())
	defer stop()
	if err := from.refresh(ctx, g, store); err != nil {
		t.Fatal(err)
	}
	p := pool.New(4)
	defer p.Close()
	s := &server.Server{Finder: &routes.Finder{Graph: g, Pool: p}, Costs: store, Now: time.Now}

	news := make(chan feed.News)
	go feed.Listen(ctx, kafka.ListenAddrs(), news)
	go func() {
		for {
			select {
			case n := <-news:
				from.switchTo(ctx, n, g, store)
			case <-ctx.Done():
				return
			}
		}
	}()

	var asked, failed, backwards atomic.Int64
	var people sync.WaitGroup
	done := make(chan struct{})
	for person := range 4 {
		people.Go(func() {
			rng, last := rand.New(rand.NewPCG(uint64(person), 1)), int64(0)
			for {
				select {
				case <-done:
					return
				default:
				}
				place := func(lat, lon float64) *pb.Point {
					return &pb.Point{Lat: lat + rng.Float64()*0.02, Lon: lon + rng.Float64()*0.02}
				}
				reply, err := s.FindRoutes(ctx, &pb.FindRoutesRequest{Start: place(13.04, 77.58), End: place(13.10, 77.60), Traffic: "usual"})
				asked.Add(1)
				if err != nil {
					failed.Add(1)
				} else if reply.Costs.Version < last {
					backwards.Add(1)
				} else {
					last = reply.Costs.Version
				}
			}
		})
	}
	for version := int64(2); version <= 6; version++ {
		put(version)
		say(t, kafka.ListenAddrs(), version)
		waitFor(t, store, version)
	}
	say(t, kafka.ListenAddrs(), 6) // the same news again
	say(t, kafka.ListenAddrs(), 3) // and old news, late
	time.Sleep(300 * time.Millisecond)
	close(done)
	people.Wait()
	if v := store.Current().Version; v != 6 {
		t.Errorf("version %d after repeated and old news, want 6", v)
	}
	if asked.Load() == 0 || failed.Load() != 0 || backwards.Load() != 0 {
		t.Errorf("%d requests, %d failed, %d saw older costs than before", asked.Load(), failed.Load(), backwards.Load())
	}
	t.Logf("%d requests during 5 changes, none failed", asked.Load())
}

func waitFor(t *testing.T, store *costs.Store, version int64) {
	t.Helper()
	for range 200 {
		if now := store.Current(); now != nil && now.Version == version {
			return
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatalf("still on version %d, want %d", store.Current().Version, version)
}

func TestNewsArrivesAfterKafkaWasAway(t *testing.T) {
	port, news := freePort(t), make(chan feed.News, 10)
	ctx, stop := context.WithCancel(context.Background())
	defer stop()
	go feed.Listen(ctx, []string{"127.0.0.1:" + strconv.Itoa(port)}, news) // Kafka isn't there yet
	time.Sleep(500 * time.Millisecond)
	kafka := pretendKafka(t, port)
	defer kafka.Close()
	say(t, kafka.ListenAddrs(), 7)
	select {
	case n := <-news:
		if n.Version != 7 || time.Since(n.Made) > time.Minute {
			t.Errorf("got %+v", n)
		}
	case <-time.After(15 * time.Second):
		t.Fatal("no news")
	}
}

func TestACopyThatStartsLateHearsTheLastNews(t *testing.T) {
	kafka := pretendKafka(t, freePort(t))
	defer kafka.Close()
	say(t, kafka.ListenAddrs(), 3)
	say(t, kafka.ListenAddrs(), 4)
	ctx, stop := context.WithCancel(context.Background())
	defer stop()
	news := make(chan feed.News, 10)
	go feed.Listen(ctx, kafka.ListenAddrs(), news)
	select {
	case n := <-news:
		if n.Version != 4 {
			t.Errorf("got version %d, want only the last one, 4", n.Version)
		}
	case <-time.After(15 * time.Second):
		t.Fatal("no news")
	}
}
