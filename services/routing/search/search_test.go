package search_test

import (
	"math"
	"math/rand/v2"
	"testing"

	"github.com/Aayush170605/SaafRoute/services/routing/graph"
	. "github.com/Aayush170605/SaafRoute/services/routing/search"
	"github.com/Aayush170605/SaafRoute/services/routing/testmap"
)

// speeds in metres per minute for major, arterial and residential roads (35, 25 and 18 km/h)
var speeds = [3]float64{35000. / 60, 25000. / 60, 18000. / 60}

func minutes(g *graph.Graph) []float64 {
	out := make([]float64, g.Roads())
	for r := range out {
		out[r] = float64(g.Metres[r]) / speeds[g.Kind[r]]
	}
	return out
}

// mix gives a realistic cost: a random share for time, and random other costs for the rest.
func mix(rng *rand.Rand, time []float64) (cost []float64, timeShare float64) {
	timeShare = rng.Float64()
	cost = make([]float64, len(time))
	for r := range cost {
		cost[r] = timeShare*time[r] + (1-timeShare)*time[r]*rng.Float64()*4
	}
	return cost, timeShare
}

// The Phase 2 gate: both algorithms give the same cost on 1,000 random trips with random weights.
func TestAStarMatchesDijkstraOn1000Trips(t *testing.T) {
	g := testmap.Load(t)
	time := minutes(g)
	rng := rand.New(rand.NewPCG(42, 42))
	perMetre := Bound(g, time)
	var cost []float64
	var share float64
	matched, dijkstraWork, aStarWork := 0, 0, 0
	for trip := range 1000 {
		if trip%10 == 0 { // new weights every 10 trips
			cost, share = mix(rng, time)
		}
		p := Problem{Graph: g, Cost: cost, Start: int32(rng.IntN(g.Junctions())), End: int32(rng.IntN(g.Junctions())),
			PerMetre: share * perMetre}
		want, got := Dijkstra(p), AStar(p)
		if want.Found != got.Found || math.Abs(want.Cost-got.Cost) > 1e-9*(1+want.Cost) {
			t.Fatalf("trip %d: Dijkstra %v %.9f, A* %v %.9f", trip, want.Found, want.Cost, got.Found, got.Cost)
		}
		checkPath(t, p, got)
		matched++
		dijkstraWork += want.Visited
		aStarWork += got.Visited
	}
	t.Logf("%d of 1000 trips match. A* finished %.0f%% as many junctions as Dijkstra",
		matched, 100*float64(aStarWork)/float64(dijkstraWork))
}

// checkPath follows the roads one by one: they must join up and add up to the cost.
func checkPath(t *testing.T, p Problem, r Result) {
	t.Helper()
	here, sum := p.Start, 0.0
	for _, road := range r.Roads {
		if p.Graph.From[road] != here {
			t.Fatal("the route has a gap")
		}
		here = p.Graph.To[road]
		sum += p.Cost[road]
	}
	if here != p.End || math.Abs(sum-r.Cost) > 1e-9*(1+sum) {
		t.Fatalf("ends at %d, want %d. Cost %.9f, want %.9f", here, p.End, sum, r.Cost)
	}
}

// Dijkstra is the answer key, so it needs its own check. Bellman-Ford is slower and works in a completely
// different way: improve every junction over and over until nothing changes.
func TestDijkstraMatchesBellmanFord(t *testing.T) {
	g := testmap.Load(t)
	rng := rand.New(rand.NewPCG(5, 5))
	cost, _ := mix(rng, minutes(g))
	for range 3 {
		start := int32(rng.IntN(g.Junctions()))
		best := make([]float64, g.Junctions())
		for i := range best {
			best[i] = math.Inf(1)
		}
		best[start] = 0
		for changed := true; changed; {
			changed = false
			for r := range g.To {
				if c := best[g.From[r]] + cost[r]; c < best[g.To[r]] {
					best[g.To[r]], changed = c, true
				}
			}
		}
		for range 100 {
			end := int32(rng.IntN(g.Junctions()))
			if got := Dijkstra(Problem{Graph: g, Cost: cost, Start: start, End: end}); math.Abs(got.Cost-best[end]) > 1e-9*(1+best[end]) {
				t.Fatalf("got %.9f, want %.9f", got.Cost, best[end])
			}
		}
	}
}

// What breaks if the estimate is too high? A* gets faster but returns worse routes. This also proves that
// the 1,000-trip test can notice a wrong estimate.
func TestAnEstimateThatIsTooHighGivesWrongAnswers(t *testing.T) {
	g := testmap.Load(t)
	time := minutes(g)
	rng := rand.New(rand.NewPCG(9, 9))
	wrong := 0
	for range 100 {
		p := Problem{Graph: g, Cost: time, Start: int32(rng.IntN(g.Junctions())), End: int32(rng.IntN(g.Junctions())),
			PerMetre: 2 * Bound(g, time)}
		if AStar(p).Cost > Dijkstra(p).Cost+1e-9 {
			wrong++
		}
	}
	if wrong == 0 {
		t.Fatal("expected some wrong answers")
	}
	t.Logf("%d of 100 trips are worse with a doubled estimate", wrong)
}

func TestStartEqualsEnd(t *testing.T) {
	g := testmap.Load(t)
	if r := AStar(Problem{Graph: g, Cost: minutes(g), Start: 7, End: 7}); !r.Found || r.Cost != 0 || len(r.Roads) != 0 {
		t.Fatalf("got %+v", r)
	}
}

func benchmark(b *testing.B, solve func(Problem) Result) {
	g := testmap.Load(b)
	time := minutes(g)
	perMetre := Bound(g, time)
	rng := rand.New(rand.NewPCG(3, 3))
	b.ReportAllocs()
	for b.Loop() {
		solve(Problem{Graph: g, Cost: time, Start: int32(rng.IntN(g.Junctions())), End: int32(rng.IntN(g.Junctions())), PerMetre: perMetre})
	}
}
func BenchmarkDijkstra(b *testing.B) { benchmark(b, Dijkstra) }
func BenchmarkAStar(b *testing.B)    { benchmark(b, AStar) }
