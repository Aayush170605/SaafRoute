// Package testmap gives tests the real road map, so they also run in CI without any download.
// Map data (c) OpenStreetMap contributors, ODbL.
package testmap

import (
	"bytes"
	"compress/gzip"
	_ "embed"
	"io"
	"math/rand/v2"
	"testing"

	"github.com/Aayush170605/SaafRoute/services/routing/graph"
)

//go:embed roadmap.bin.gz
var packed []byte

func Data(t testing.TB) []byte {
	t.Helper()
	r, err := gzip.NewReader(bytes.NewReader(packed))
	if err != nil {
		t.Fatal(err)
	}
	data, err := io.ReadAll(r)
	if err != nil {
		t.Fatal(err)
	}
	return data
}

func Load(t testing.TB) *graph.Graph {
	t.Helper()
	g, err := graph.Load(Data(t))
	if err != nil {
		t.Fatal(err)
	}
	return g
}

// Place is a random point on a road or on a private lane.
func Place(g *graph.Graph, rng *rand.Rand) (lat, lon float64) {
	p := g.Middle(int32(rng.IntN(g.Roads())))
	return p.Lat, p.Lon
}
