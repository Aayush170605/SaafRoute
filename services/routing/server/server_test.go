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
	"github.com/Aayush170605/SaafRoute/services/routing/search"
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
			if c.Time < -1e-6 || c.Time > 0.2 {
				t.Fatalf("%v takes %+.0f%% time, but the limit is 20%%", r.Tags, c.Time*100)
			}
			if got := r.Totals.Minutes/fastest.Totals.Minutes - 1; math.Abs(got-c.Time) > 1e-9 {
				t.Fatal("the change doesn't match the totals")
			}
		}
		checkTags(t, reply.Routes)
	}
	if several < 40 {
		t.Fatalf("only %d of 100 trips have a choice", several)
	}
}

// Every tag is on exactly one route, no route is without one, and each tag is true: nothing else we show is better at it.
func checkTags(t *testing.T, shown []*pb.Route) {
	t.Helper()
	least := map[string]float64{routes.Shortest: 0.02, routes.Quietest: 0.05, routes.Cleanest: 0.05} // clearly better than the fastest
	value := func(tag string, r *pb.Route) float64 {
		c := r.Change
		switch {
		case c == nil:
			return 0 // the fastest itself
		case tag == routes.Shortest:
			return r.Metres/shown[0].Metres - 1
		case tag == routes.Quietest:
			return c.Noise
		case c.Pm25 >= 0.05:
			return math.Inf(1)
		default:
			return (c.Pm25 + c.Fumes) / 2
		}
	}
	owner := map[string]*pb.Route{}
	for _, r := range shown {
		if len(r.Tags) == 0 {
			t.Fatal("a route has no tag")
		}
		for _, tag := range r.Tags {
			if owner[tag] != nil {
				t.Fatalf("two routes are the %s", tag)
			}
			owner[tag] = r
		}
	}
	if len(owner) != 4 || owner[routes.Fastest] != shown[0] {
		t.Fatalf("got tags %v, and the first route must be the fastest", owner)
	}
	for tag, clear := range least {
		has := value(tag, owner[tag])
		if owner[tag] != shown[0] && has > -clear {
			t.Fatalf("%s isn't clearly better than the fastest: %+.3f", tag, has)
		}
		for _, r := range shown {
			if v := value(tag, r); v < has && v <= -clear {
				t.Fatalf("%s isn't true: %+.3f, but another route has %+.3f", tag, has, v)
			}
		}
	}
}

func last(v []int32) int32 { return v[len(v)-1] }

func randomPlace(g *graph.Graph, rng *rand.Rand) *pb.Point {
	lat, lon := testmap.Place(g, rng)
	return &pb.Point{Lat: lat, Lon: lon}
}

func length(r *pb.Route) float64 {
	sum := 0.0
	for i := 1; i < len(r.LineLat); i++ {
		sum += graph.Distance(graph.At(float64(r.LineLat[i-1])/1e6, float64(r.LineLon[i-1])/1e6),
			graph.At(float64(r.LineLat[i])/1e6, float64(r.LineLon[i])/1e6))
	}
	return sum
}

// A real trip that went wrong on a phone. The start was put on a street behind the campus wall, which made it 10.5 km. Google says 12.9.
func TestTheTripFromTheCollegeGoesThroughItsGate(t *testing.T) {
	s := newServer(t)
	college, techPark := &pb.Point{Lat: 13.12939, Lon: 77.5879}, &pb.Point{Lat: 13.06854, Lon: 77.59196}
	reply, err := s.FindRoutes(context.Background(), &pb.FindRoutesRequest{Start: college, End: techPark, Limit: 0.3, Traffic: "usual"})
	if err != nil {
		t.Fatal(err)
	}
	for _, r := range reply.Routes {
		atGate := false
		for i := range r.LineLat { // the road along the east side of the campus
			atGate = atGate || r.LineLat[i] > 13_130_000 && r.LineLat[i] < 13_136_000 && r.LineLon[i] > 77_588_800 && r.LineLon[i] < 77_591_000
		}
		if !atGate || r.Metres < 11_000 || r.Metres > 15_000 {
			t.Errorf("%v: %.1f km, through the gate: %v", r.Tags, r.Metres/1000, atGate)
		}
	}
}

// likeAnApp drives the fastest way from stop to stop. It has not heard of any road that we know is closed.
func likeAnApp(t *testing.T, g *graph.Graph, table *costs.Table, trip routes.Trip, r routes.Route) map[int32]bool {
	way, from := map[int32]bool{}, trip.Start.Junction
	drive := func(to int32) {
		for _, road := range search.AStar(search.Problem{Graph: g, Cost: table.App, PerMetre: table.PerMetre,
			Start: from, End: to, Lanes: [2]int32{trip.Start.Lane, trip.End.Lane}}).Roads {
			way[road] = true
		}
	}
	for _, stop := range r.Stops {
		i := slices.IndexFunc(r.Roads, func(road int32) bool { return g.Middle(road) == stop })
		if i < 0 || g.OneWay(r.Roads[i]) || g.Lane[r.Roads[i]] != 0 {
			t.Fatalf("%v: the stop %v isn't in the middle of a two-way public road of this route", r.Tags, stop)
		}
		drive(g.From[r.Roads[i]])
		way[r.Roads[i]], from = true, g.To[r.Roads[i]]
	}
	drive(trip.End.Junction)
	return way
}

// What the phone gets: never a stop on the fastest route, at most three on the others, and each one on the route itself.
func TestStopsForTheMapApp(t *testing.T) {
	s := newServer(t)
	g := s.Finder.Graph
	table := s.Costs.Current().Table("usual")
	rng := rand.New(rand.NewPCG(31, 31))
	others, stops, without, kept := 0, 0, 0, 0.0
	for range 80 {
		a, b := randomPlace(g, rng), randomPlace(g, rng)
		trip := routes.Trip{Start: g.Leave(a.Lat, a.Lon), End: g.Arrive(b.Lat, b.Lon)}
		found, err := s.Finder.Find(context.Background(), table, trip, 0.3)
		if err != nil {
			continue // the same junction twice
		}
		for i, r := range found {
			if i == 0 && len(r.Stops) > 0 || len(r.Stops) > 3 {
				t.Fatalf("%v has %d stops", r.Tags, len(r.Stops))
			}
			if i == 0 {
				continue
			}
			way, both := likeAnApp(t, g, table, trip, r), 0.0
			for _, road := range r.Roads {
				if way[road] {
					both += float64(g.Metres[road])
				}
			}
			others, stops, kept = others+1, stops+len(r.Stops), kept+both/r.Metres
			if len(r.Stops) == 0 {
				without++
			}
		}
	}
	average := kept / float64(others)
	t.Logf("%d routes, %.1f stops each, %d without. An app would follow %.0f%% of our way", others, float64(stops)/float64(others), without, 100*average)
	if others < 40 || without > others/10 || average < 0.75 {
		t.Fatal("the stops don't keep the app on our routes")
	}
}

// Google Maps may not know about a road that we closed an hour ago. Without a stop it would send people straight into it.
func TestStopsKeepTheMapAppOffAClosedRoad(t *testing.T) {
	s := newServer(t)
	g := s.Finder.Graph
	rng := rand.New(rand.NewPCG(77, 77))
	into, still := 0, 0 // how many routes lead into the closed road without stops, and how many still do with them
	for range 25 {
		a, b := randomPlace(g, rng), randomPlace(g, rng)
		trip := routes.Trip{Start: g.Leave(a.Lat, a.Lon), End: g.Arrive(b.Lat, b.Lon)}
		found, err := s.Finder.Find(context.Background(), s.Costs.Current().Table("usual"), trip, 0.3)
		if err != nil || len(found[0].Roads) < 30 {
			continue
		}
		roads := found[0].Roads
		shut := roads[len(roads)/2-3 : len(roads)/2+3]
		snap, err := costs.Load(testmap.Costs(t, g, 9, shut...), g)
		if err != nil {
			t.Fatal(err)
		}
		table := snap.Table("usual")
		again, err := s.Finder.Find(context.Background(), table, trip, 0.3)
		if err != nil {
			continue // there is no way around it
		}
		blocked := func(r routes.Route) bool {
			way := likeAnApp(t, g, table, trip, r)
			return slices.ContainsFunc(shut, func(road int32) bool { return way[road] })
		}
		for _, r := range again {
			if blocked(routes.Route{Tags: r.Tags, Roads: r.Roads}) {
				into++
			}
			if blocked(r) {
				still++
			}
			if blocked(r) != r.IntoClosed {
				t.Fatalf("%v: goes into the closed road: %v, but we say %v", r.Tags, blocked(r), r.IntoClosed)
			}
		}
	}
	t.Logf("%d routes would lead into the closed road, and %d of them still do with our stops", into, still)
	if into < 15 || still > into/4 {
		t.Fatal("the stops don't keep the app off closed roads")
	}
}

// "via Bellary Road and Outer Ring Road": at most two roads, each a real part of the route, in driving order.
func TestARouteNamesItsMainRoads(t *testing.T) {
	s := newServer(t)
	g := s.Finder.Graph
	reply, err := s.FindRoutes(context.Background(), &pb.FindRoutesRequest{Start: yelahanka, End: manyata, Limit: 0.2, Traffic: "usual"})
	if err != nil {
		t.Fatal(err)
	}
	if got := reply.Routes[0].Via; !slices.Equal(got, []string{"Bellary Road", "Outer Ring Road"}) {
		t.Fatalf("the fastest route goes via %q", got)
	}
	table := s.Costs.Current().Table("usual")
	rng := rand.New(rand.NewPCG(9, 9))
	for range 40 {
		a, b := randomPlace(g, rng), randomPlace(g, rng)
		found, err := s.Finder.Find(context.Background(), table, routes.Trip{Start: g.Leave(a.Lat, a.Lon), End: g.Arrive(b.Lat, b.Lon)}, 0.2)
		if err != nil {
			continue
		}
		for _, r := range found {
			metres, first := map[string]float64{}, map[string]int{}
			for i, road := range r.Roads {
				name := g.Name(road)
				if metres[name] == 0 {
					first[name] = i
				}
				metres[name] += float64(g.Metres[road])
			}
			if len(r.Via) > 2 || len(r.Via) == 2 && first[r.Via[0]] >= first[r.Via[1]] {
				t.Fatalf("via %q", r.Via)
			}
			for _, name := range r.Via {
				if name == "" || metres[name] < 0.05*r.Metres {
					t.Fatalf("%q has only %.0f of %.0f m", name, metres[name], r.Metres)
				}
			}
			for name, m := range metres { // and none that we left out is longer
				if name != "" && !slices.Contains(r.Via, name) && m >= 0.05*r.Metres && (len(r.Via) < 2 || m > min(metres[r.Via[0]], metres[r.Via[1]])) {
					t.Fatalf("%q is missing from %q", name, r.Via)
				}
			}
		}
	}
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

// An approved closure changes the route, and the old route returns when the closure has ended (CP-24).
func TestAClosedRoadChangesTheRouteAndThenItComesBack(t *testing.T) {
	s := newServer(t)
	g := s.Finder.Graph
	ask := func() []*pb.Route {
		reply, err := s.FindRoutes(context.Background(), &pb.FindRoutesRequest{Start: yelahanka, End: manyata, Limit: 0.3, Traffic: "usual"})
		if err != nil {
			t.Fatal(err)
		}
		return reply.Routes
	}
	offer := func(version int64, closed ...int32) {
		next, err := costs.Load(testmap.Costs(t, g, version, closed...), g)
		if err != nil || !s.Costs.Offer(next) {
			t.Fatal("the new costs were refused", err)
		}
	}
	before := ask()
	trip := routes.Trip{Start: g.Leave(yelahanka.Lat, yelahanka.Lon), End: g.Arrive(manyata.Lat, manyata.Lon)}
	found, err := s.Finder.Find(context.Background(), s.Costs.Current().Table("usual"), trip, 0.3)
	if err != nil {
		t.Fatal(err)
	}
	roads := found[0].Roads
	shut := roads[len(roads)/2-3 : len(roads)/2+3]

	offer(2, shut...)
	during := ask()
	if slices.Equal(during[0].LineLat, before[0].LineLat) || during[0].Totals.Minutes < before[0].Totals.Minutes {
		t.Fatal("the closure changed nothing")
	}
	again, _ := s.Finder.Find(context.Background(), s.Costs.Current().Table("usual"), trip, 0.3)
	for _, r := range again {
		for _, road := range r.Roads {
			if slices.Contains(shut, road) {
				t.Fatalf("%v uses a closed road", r.Tags)
			}
		}
	}

	offer(3)
	if after := ask(); !slices.Equal(after[0].LineLat, before[0].LineLat) || len(after) != len(before) {
		t.Fatal("the old route didn't come back")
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
