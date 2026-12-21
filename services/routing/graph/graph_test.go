package graph_test

import (
	"math"
	"math/rand/v2"
	"testing"

	"github.com/Aayush170605/SaafRoute/services/routing/graph"
	"github.com/Aayush170605/SaafRoute/services/routing/testmap"
)

func TestNearestMatchesCheckingEveryJunction(t *testing.T) {
	g := testmap.Load(t)
	rng := rand.New(rand.NewPCG(1, 1))
	for range 500 {
		lat, lon := 13.00+rng.Float64()*0.17, 77.52+rng.Float64()*0.16 // a little off the map too
		_, got := g.Nearest(lat, lon)
		want := math.Inf(1)
		for _, p := range g.Points {
			want = min(want, graph.Distance(graph.At(lat, lon), p))
		}
		if got != want {
			t.Fatalf("%.5f,%.5f: got %.3f m, want %.3f m", lat, lon, got, want)
		}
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
