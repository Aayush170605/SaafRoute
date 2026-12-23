package graph_test

import (
	"math"
	"math/rand/v2"
	"testing"

	"github.com/Aayush170605/SaafRoute/services/routing/graph"
	"github.com/Aayush170605/SaafRoute/services/routing/testmap"
)

// The index only looks at the squares around a place. The answer key looks at every road, in a slower and simpler way.
func TestTheRoadBesideAPlaceMatchesCheckingEveryRoad(t *testing.T) {
	g := testmap.Load(t)
	rng := rand.New(rand.NewPCG(1, 1))
	campus := 0
	for n := range 60 {
		lat, lon := 13.01+rng.Float64()*0.15, 77.53+rng.Float64()*0.14 // a little off the map too
		leaving, got := n%2 == 0, g.Arrive(lat, lon)
		if leaving {
			got = g.Leave(lat, lon)
		}
		want, chosen := math.Inf(1), math.Inf(1)
		for road := range int32(g.Roads()) {
			gap, along := closest(g, road, lat, lon)
			if leaving {
				along = float64(g.Metres[road]) - along
			}
			score := 20*gap + along
			if g.Lane[road] != 0 {
				score++
			}
			if road == got.Road {
				chosen = score
			}
			if !g.Copy(road) {
				want = min(want, score)
			}
		}
		if chosen > want+2 { // metres. The answer key is a little rough
			t.Fatalf("%.5f,%.5f: road %d has %.1f, but the best has %.1f", lat, lon, got.Road, chosen, want)
		}
		if end := map[bool]int32{true: g.To[got.Road], false: g.From[got.Road]}[leaving]; end != got.Junction || g.Copy(got.Road) || got.Lane != g.Lane[got.Road] {
			t.Fatalf("wrong end of the road: %+v", got)
		}
		if got.Lane != 0 {
			campus++
		}
	}
	if campus == 0 || campus == 60 {
		t.Fatalf("%d of 60 places are beside a private lane", campus)
	}
}

// closest tries a point on every metre or so of the road.
func closest(g *graph.Graph, road int32, lat, lon float64) (gap, along float64) {
	lats, lons := g.Line(road)
	east := math.Cos(lat * math.Pi / 180)
	const metres = 111194.93 // per degree
	gap = math.Inf(1)
	done := 0.0
	for i := 1; i < len(lats); i++ {
		x0, y0 := (float64(lons[i-1])/1e6-lon)*east*metres, (float64(lats[i-1])/1e6-lat)*metres
		x1, y1 := (float64(lons[i])/1e6-lon)*east*metres, (float64(lats[i])/1e6-lat)*metres
		length := math.Hypot(x1-x0, y1-y0)
		if math.Hypot(x0, y0)-length < gap+1 { // else this piece is too far away to matter
			steps := int(length) + 1
			for s := range steps + 1 {
				part := float64(s) / float64(steps)
				if d := math.Hypot(x0+part*(x1-x0), y0+part*(y1-y0)); d < gap {
					gap, along = d, done+part*length
				}
			}
		}
		done += length
	}
	return gap, along
}

// A trip from this college used to start at a street behind the campus wall, 2 km too short. It starts inside the campus now.
func TestACollegeStartsInsideItsCampus(t *testing.T) {
	g := testmap.Load(t)
	if d := g.Leave(13.12939, 77.5879); d.Lane == 0 || d.Metres > 30 {
		t.Fatalf("the trip starts on a public road, or far away: %+v", d)
	}
}

// A* depends on this: a road can't be shorter than the straight line between its ends.
func TestRoadsAreNeverShorterThanTheStraightLine(t *testing.T) {
	g := testmap.Load(t)
	for r := range g.To {
		straight := graph.Distance(g.Points[g.From[r]], g.Points[g.To[r]])
		if float64(g.Metres[r]) < straight*0.999-0.3 { // positions are rounded to 11 cm
			t.Fatalf("road %d is %.2f m but its ends are %.2f m apart", r, g.Metres[r], straight)
		}
	}
}

func TestDamagedFilesGiveAnErrorAndNeverPanic(t *testing.T) {
	data := testmap.Data(t)
	for _, size := range []int{0, 5, 12, 200, len(data) / 2, len(data) - 1} {
		if _, err := graph.Load(data[:size]); err == nil {
			t.Fatalf("a file cut to %d bytes was accepted", size)
		}
	}
	rng := rand.New(rand.NewPCG(2, 2))
	for range 20 {
		broken := append([]byte(nil), data...)
		for range 50 {
			broken[rng.IntN(len(broken))] ^= byte(1 + rng.IntN(255))
		}
		_, _ = graph.Load(broken) // may pass or fail, but must not panic
	}
}

func BenchmarkLoad(b *testing.B) {
	data := testmap.Data(b)
	b.ReportAllocs()
	for b.Loop() {
		if _, err := graph.Load(data); err != nil {
			b.Fatal(err)
		}
	}
}
