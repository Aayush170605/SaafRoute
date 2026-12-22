package server_test

import (
	"context"
	"math"
	"math/rand/v2"
	"slices"
	"sync"
	"testing"
	"time"

	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/status"
	"google.golang.org/protobuf/types/known/timestamppb"

	pb "github.com/Aayush170605/SaafRoute/proto/routingpb"
	"github.com/Aayush170605/SaafRoute/services/routing/costs"
	"github.com/Aayush170605/SaafRoute/services/routing/graph"
	"github.com/Aayush170605/SaafRoute/services/routing/pool"
	"github.com/Aayush170605/SaafRoute/services/routing/routes"
	"github.com/Aayush170605/SaafRoute/services/routing/server"
	"github.com/Aayush170605/SaafRoute/services/routing/testmap"
)

var (
	yelahanka = &pb.Point{Lat: 13.1007, Lon: 77.5963}
	manyata   = &pb.Point{Lat: 13.0484, Lon: 77.6207}
)

func newServer(t testing.TB) *server.Server {
	g := testmap.Load(t)
	first, err := costs.Load(testmap.Costs(t, g, 1), g)
	if err != nil {
		t.Fatal(err)
	}
	p := pool.New(4)
	t.Cleanup(p.Close)
	s := &server.Server{Finder: &routes.Finder{Graph: g, Pool: p}, Costs: &costs.Store{}, Now: time.Now}
	s.Costs.Offer(first)
	return s
}

func TestRoutesFollowTheRules(t *testing.T) {
	s := newServer(t)
	g := s.Finder.Graph
	rng := rand.New(rand.NewPCG(11, 11))
	several := 0
	for range 100 {
		a, b := randomPlace(g, rng), randomPlace(g, rng)
		reply, err := s.FindRoutes(context.Background(), &pb.FindRoutesRequest{Start: a, End: b, Limit: 0.2, Traffic: "usual"})
		if status.Code(err) == codes.InvalidArgument {
			continue // the same junction twice
		}
		if err != nil {
			t.Fatal(err)
		}
		if n := len(reply.Routes); n < 1 || n > routes.Most {
			t.Fatalf("%d routes", n)
		} else if n > 1 {
			several++
		}
		fastest := reply.Routes[0]
		for i, r := range reply.Routes {
			if len(r.LineLat) != len(r.LineLon) || r.LineLat[0] != fastest.LineLat[0] || last(r.LineLat) != last(fastest.LineLat) {
				t.Fatal("routes start or end in different places")
			}
			if d := length(r); math.Abs(d-r.Metres) > 0.01*r.Metres+5 {
				t.Fatalf("the drawn line is %.0f m but the route is %.0f m", d, r.Metres)
			}
			if i == 0 {
				continue
			}
			c := r.Change
			if c.Time < -1e-6 || c.Time > 0.2 || min(c.Pm25, c.Fumes, c.Crashes, c.Noise) > -0.05 || c.Shared > 0.8 {
				t.Fatalf("route %q breaks a rule: %v", r.Label, c)
			}
			gain := map[string]float64{"Cleaner air": min(c.Fumes, c.Pm25), "Fewer crashes": c.Crashes, "Quieter": c.Noise}
			if v, named := gain[r.Label]; named && v > -0.05 {
				t.Fatalf("%q isn't true: %v", r.Label, c)
			}
			if got := r.Totals.Minutes/fastest.Totals.Minutes - 1; math.Abs(got-c.Time) > 1e-9 {
				t.Fatal("the change doesn't match the totals")
			}
		}
	}
	if several < 40 {
		t.Fatalf("only %d of 100 trips have a choice", several)
	}
}

func last(v []int32) int32 { return v[len(v)-1] }

func randomPlace(g *graph.Graph, rng *rand.Rand) *pb.Point {
	p := g.Middle(int32(rng.IntN(g.Roads())))
	return &pb.Point{Lat: p.Lat, Lon: p.Lon}
}

func length(r *pb.Route) float64 {
	sum := 0.0
	for i := 1; i < len(r.LineLat); i++ {
		sum += graph.Distance(graph.At(float64(r.LineLat[i-1])/1e6, float64(r.LineLon[i-1])/1e6),
			graph.At(float64(r.LineLat[i])/1e6, float64(r.LineLon[i])/1e6))
	}
	return sum
}

func TestBadRequests(t *testing.T) {
	s := newServer(t)
	for name, q := range map[string]*pb.FindRoutesRequest{
		"nothing":        {},
		"no end":         {Start: yelahanka},
		"same place":     {Start: yelahanka, End: yelahanka},
		"outside":        {Start: yelahanka, End: &pb.Point{Lat: 12.97, Lon: 77.59}},
		"not a number":   {Start: yelahanka, End: &pb.Point{Lat: math.NaN(), Lon: 77.6}},
		"negative limit": {Start: yelahanka, End: manyata, Limit: -0.1},
		"NaN limit":      {Start: yelahanka, End: manyata, Limit: math.NaN()},
		"bad traffic":    {Start: yelahanka, End: manyata, Traffic: "flying"},
	} {
		if _, err := s.FindRoutes(context.Background(), q); status.Code(err) != codes.InvalidArgument {
			t.Errorf("%s: got %v", name, err)
		}
	}
}

func TestDepartureDecidesTheTraffic(t *testing.T) {
	s := newServer(t)
	for clock, want := range map[string]string{ // the test costs are jammed at 9 and quiet at 3, on weekdays
		"2026-12-21T09:30:00+05:30": "jammed", "2026-12-21T03:59:00+05:30": "quiet",
		"2026-12-21T04:00:00Z": "jammed", "2026-12-20T09:30:00+05:30": "usual",
	} {
		at, err := time.Parse(time.RFC3339, clock)
		if err != nil {
			t.Fatal(err)
		}
		r, err := s.FindRoutes(context.Background(), &pb.FindRoutesRequest{Start: yelahanka, End: manyata, Departure: timestamppb.New(at)})
		if err != nil || r.Traffic != want {
			t.Errorf("%s: got %v, want %s (%v)", clock, r.GetTraffic(), want, err)
		}
	}
}

func TestACancelledRequestStops(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if _, err := newServer(t).FindRoutes(ctx, &pb.FindRoutesRequest{Start: yelahanka, End: manyata}); status.Code(err) != codes.Canceled {
		t.Fatalf("got %v", err)
	}
}

// Costs change while requests are running. Every answer must use one whole version.
func TestCostsCanChangeUnderLoad(t *testing.T) {
	s := newServer(t)
	g := s.Finder.Graph
	var next []*costs.Snapshot
	for v := int64(2); v <= 6; v++ {
		snap, err := costs.Load(testmap.Costs(t, g, v), g)
		if err != nil {
			t.Fatal(err)
		}
		next = append(next, snap)
	}
	var users sync.WaitGroup
	for range 8 {
		users.Go(func() {
			seen := int64(0)
			for range 15 {
				r, err := s.FindRoutes(context.Background(), &pb.FindRoutesRequest{Start: yelahanka, End: manyata, Traffic: "usual"})
				if err != nil || r.Costs.Version < seen {
					t.Errorf("version went from %d to %v (%v)", seen, r.GetCosts(), err)
					return
				}
				seen = r.Costs.Version
			}
		})
	}
	for _, snap := range next {
		s.Costs.Offer(snap)
		time.Sleep(5 * time.Millisecond)
	}
	users.Wait()
	if s.Costs.Offer(next[0]) || s.Costs.Current().Version != 6 {
		t.Fatal("an older version replaced a newer one")
	}
}

func TestCostsForAnotherMapAreRefused(t *testing.T) {
	g := testmap.Load(t)
	data := testmap.Costs(t, g, 1)
	i := slices.Index(data, g.ID[0])
	for ; string(data[i:i+len(g.ID)]) != g.ID; i++ {
	}
	data[i] ^= 1
	if _, err := costs.Load(data, g); err == nil {
		t.Fatal("accepted")
	}
}

func BenchmarkFindRoutes(b *testing.B) {
	s := newServer(b)
	rng := rand.New(rand.NewPCG(4, 4))
	b.ReportAllocs()
	for b.Loop() {
		_, _ = s.FindRoutes(context.Background(), &pb.FindRoutesRequest{Start: randomPlace(s.Finder.Graph, rng), End: randomPlace(s.Finder.Graph, rng), Traffic: "usual"})
	}
}
