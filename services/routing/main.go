// The routing service: loads the road map, keeps its costs fresh and answers FindRoutes.
package main

import (
	"context"
	"fmt"
	"log/slog"
	"net"
	"os"
	"os/signal"
	"runtime"
	"strings"
	"syscall"
	"time"

	"github.com/redis/go-redis/v9"
	"go.opentelemetry.io/otel"
	"google.golang.org/grpc"
	"google.golang.org/grpc/health"
	healthpb "google.golang.org/grpc/health/grpc_health_v1"
	"google.golang.org/grpc/keepalive"

	pb "github.com/Aayush170605/SaafRoute/proto/routingpb"
	"github.com/Aayush170605/SaafRoute/services/routing/costs"
	"github.com/Aayush170605/SaafRoute/services/routing/feed"
	"github.com/Aayush170605/SaafRoute/services/routing/graph"
	"github.com/Aayush170605/SaafRoute/services/routing/pool"
	"github.com/Aayush170605/SaafRoute/services/routing/routes"
	"github.com/Aayush170605/SaafRoute/services/routing/server"
	"github.com/Aayush170605/SaafRoute/services/shared/telemetry"
)

func setting(name, otherwise string) string {
	if v := os.Getenv(name); v != "" {
		return v
	}
	return otherwise
}

func main() {
	if err := run(); err != nil {
		slog.Error("routing stopped", "error", err)
		os.Exit(1)
	}
}

func run() error {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	// Answer health checks from the start, but say "not ready" until the map and costs are loaded.
	listener, err := net.Listen("tcp", setting("ROUTING_ADDR", "127.0.0.1:50051"))
	if err != nil {
		return err
	}
	finish := telemetry.Start(ctx, "routing")
	defer finish()
	// Ending each connection after half a minute makes callers look again, so they also find copies that started later.
	// Requests that are still running get ten more seconds.
	api, ready := grpc.NewServer(grpc.UnaryInterceptor(watch()), grpc.KeepaliveParams(keepalive.ServerParameters{
		MaxConnectionAge: 30 * time.Second, MaxConnectionAgeGrace: 10 * time.Second})), health.NewServer()
	ready.SetServingStatus("", healthpb.HealthCheckResponse_NOT_SERVING)
	ready.SetServingStatus("alive", healthpb.HealthCheckResponse_SERVING) // waiting for costs is no reason to restart us
	healthpb.RegisterHealthServer(api, ready)
	finder, store := &routes.Finder{}, &costs.Store{}
	gate := &waiting{next: &server.Server{Finder: finder, Costs: store, Now: time.Now}, ready: make(chan struct{})}
	pb.RegisterRoutingServer(api, gate)
	failed := make(chan error, 1)
	go func() { failed <- api.Serve(listener) }()

	began := time.Now()
	data, err := os.ReadFile(setting("MAP_FILE", "data/raw/roadmap.bin"))
	if err != nil {
		return fmt.Errorf("road map: %w", err)
	}
	if finder.Graph, err = graph.Load(data); err != nil {
		return err
	}
	finder.Pool = pool.New(runtime.GOMAXPROCS(0))
	defer finder.Pool.Close()
	mapTime := time.Since(began)

	from := source{file: setting("COSTS_FILE", "data/raw/costs.bin")}
	if url := os.Getenv("REDIS_URL"); url != "" {
		options, err := redis.ParseURL(url)
		if err != nil {
			return fmt.Errorf("REDIS_URL: %w", err)
		}
		from.redis = redis.NewClient(options)
		defer from.redis.Close()
	}
	for store.Current() == nil { // costs may arrive a little later than we do
		if err := from.refresh(ctx, finder.Graph, store); err != nil {
			slog.Warn("no road costs yet", "error", err)
			select {
			case <-ctx.Done():
				api.Stop()
				return nil
			case <-time.After(2 * time.Second):
			}
		}
	}
	close(gate.ready)
	ready.SetServingStatus("", healthpb.HealthCheckResponse_SERVING)
	runtime.GC()
	var memory runtime.MemStats
	runtime.ReadMemStats(&memory)
	slog.Info("routing is ready", "address", listener.Addr().String(), "junctions", finder.Graph.Junctions(),
		"roads", finder.Graph.Roads(), "map_ms", mapTime.Milliseconds(), "memory_mb", memory.HeapAlloc/1e6,
		"costs_version", store.Current().Version)

	// Kafka tells us at once when there are new costs. A slow look in Redis covers a message that got lost.
	// Without Kafka, that look is the only way, so it happens more often.
	news, every := make(chan feed.News), 30*time.Second
	if brokers := os.Getenv("KAFKA_BROKERS"); brokers != "" {
		every = 5 * time.Minute
		go feed.Listen(ctx, strings.Split(brokers, ","), news)
	}
	describe(store)
	tick := time.NewTicker(every)
	defer tick.Stop()
	for {
		select {
		case n := <-news:
			from.switchTo(ctx, n, finder.Graph, store)
		case <-tick.C:
			if err := from.refresh(ctx, finder.Graph, store); err != nil {
				slog.Warn("keeping the old road costs", "version", store.Current().Version, "error", err)
			}
		case err := <-failed:
			return err
		case <-ctx.Done():
			ready.SetServingStatus("", healthpb.HealthCheckResponse_NOT_SERVING)
			finished := make(chan struct{})
			go func() { api.GracefulStop(); close(finished) }() // finish the requests we have
			select {
			case <-finished:
			case <-time.After(10 * time.Second):
				api.Stop()
			}
			return nil
		}
	}
}

// source is where road costs come from: Redis if it is set up and working, or else a file.
type source struct {
	redis *redis.Client
	file  string
}

const redisKey = "saafroute:costs"

// switchTo makes sure we use at least the version that Kafka told us about.
//
// The new costs are loaded and checked beside the old ones, while requests keep using the old ones. Then one pointer
// changes (costs.Store). Requests that already started finish on the old version, so nobody waits and nobody gets a mix.
// The same message twice changes nothing, because we already have that version.
func (s source) switchTo(ctx context.Context, n feed.News, g *graph.Graph, store *costs.Store) {
	if n.Version <= store.Current().Version {
		return
	}
	ctx, step := otel.Tracer("saafroute").Start(n.Join(ctx), "switch road costs")
	defer step.End()
	for wait := 200 * time.Millisecond; wait < 5*time.Second; wait *= 2 {
		err := s.refresh(ctx, g, store)
		if err == nil && store.Current().Version >= n.Version {
			took := time.Since(n.Made)
			slog.Info("switched to the new road costs", "version", store.Current().Version, "ms_since_news", took.Milliseconds())
			numbers.delay.Record(ctx, took.Seconds())
			return
		}
		slog.Warn("can't load the new road costs yet", "version", n.Version, "error", err)
		select {
		case <-ctx.Done():
			return
		case <-time.After(wait):
		}
	}
	slog.Warn("keeping the old road costs. The next look in Redis tries again", "version", store.Current().Version)
}

func (s source) refresh(ctx context.Context, g *graph.Graph, store *costs.Store) error {
	var problems []string
	if s.redis != nil {
		ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
		defer cancel()
		// Ask for the small version number first. Download the 6 MB only when it has changed.
		version, err := s.redis.Get(ctx, redisKey+":version").Int64()
		if err == nil && store.Current() != nil && version <= store.Current().Version {
			return nil
		}
		if err == nil {
			var data []byte
			if data, err = s.redis.Get(ctx, redisKey).Bytes(); err == nil {
				if err = accept(data, g, store); err == nil {
					return nil
				}
			}
		}
		problems = append(problems, "redis: "+err.Error())
	}
	data, err := os.ReadFile(s.file)
	if err == nil {
		err = accept(data, g, store)
	}
	if err == nil {
		return nil
	}
	return fmt.Errorf("%s", strings.Join(append(problems, err.Error()), "; "))
}

func accept(data []byte, g *graph.Graph, store *costs.Store) error {
	next, err := costs.Load(data, g)
	if err != nil {
		return err
	}
	if store.Offer(next) {
		slog.Info("using new road costs", "version", next.Version, "pm25", next.PM25)
	}
	return nil
}
