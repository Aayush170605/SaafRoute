// Package graph holds the road map in memory.
//
// Everything is a plain array indexed by a number, not a map of objects. The numbers sit next to each
// other in memory, so the search reads them quickly and the garbage collector has almost nothing to do.
package graph

import (
	"encoding/json"
	"errors"
	"fmt"
	"math"

	"github.com/Aayush170605/SaafRoute/services/routing/pack"
)

const (
	Major, Arterial, Residential = 0, 1, 2

	flagSignal, flagOneWay, flagBesideMajor, flagCopy = 1, 2, 4, 8

	earthRadius = 6371008.8 // metres
)

// Point is a place in metres from the centre of the Earth. The straight line between two of these is
// never longer than the road between them, which is exactly what A* needs.
type Point struct{ X, Y, Z float64 }

func At(lat, lon float64) Point {
	a, b := lat*math.Pi/180, lon*math.Pi/180
	return Point{earthRadius * math.Cos(a) * math.Cos(b), earthRadius * math.Cos(a) * math.Sin(b), earthRadius * math.Sin(a)}
}

func Distance(a, b Point) float64 {
	dx, dy, dz := a.X-b.X, a.Y-b.Y, a.Z-b.Z
	return math.Sqrt(dx*dx + dy*dy + dz*dz)
}

type Graph struct {
	ID     string
	Points []Point // one per junction

	// The roads leaving junction j are numbers FirstRoad[j] up to, but not including, FirstRoad[j+1].
	FirstRoad []int32
	From, To  []int32
	Metres    []float32
	Kind      []uint8

	// Lane is 0 on a public road. On a private one, inside a campus or a gated layout, it is the number of its group. A trip may
	// only use the groups where it starts or ends (docs/decisions.md, D41).
	Lane []int32

	flags            []uint8
	name             []int32
	names            []string
	lineStart        []int32
	lineLat, lineLon []int32
	squares          *grid
}

func Load(data []byte) (*Graph, error) {
	f, err := pack.Read(pack.Map, data)
	if err != nil {
		return nil, err
	}
	var facts struct {
		MapID string `json:"map_id"`
		Names []string
	}
	if err := json.Unmarshal(f.Header, &facts); err != nil {
		return nil, err
	}
	lat, lon := f.Ints("junction_lat"), f.Ints("junction_lon")
	g := &Graph{ID: facts.MapID, names: facts.Names,
		FirstRoad: f.Ints("first_road"), To: f.Ints("to"), Metres: f.Floats("metres"), Kind: f.Bytes("kind"),
		Lane: f.Ints("lane"), flags: f.Bytes("flags"), name: f.Ints("name"),
		lineStart: f.Ints("line_start"), lineLat: f.Ints("line_lat"), lineLon: f.Ints("line_lon")}
	if err := g.check(len(lat), len(lon)); err != nil {
		return nil, fmt.Errorf("bad road map: %w", err)
	}
	g.Points = make([]Point, len(lat))
	for i := range lat {
		g.Points[i] = At(float64(lat[i])/1e6, float64(lon[i])/1e6)
	}
	g.From = make([]int32, len(g.To))
	for j := range g.Points {
		for r := g.FirstRoad[j]; r < g.FirstRoad[j+1]; r++ {
			g.From[r] = int32(j)
		}
	}
	g.squares = newGrid(g)
	return g, nil
}

// check makes sure no number in the file points outside an array.
func (g *Graph) check(lats, lons int) error {
	roads := len(g.To)
	if lats == 0 || lats != lons || len(g.FirstRoad) != lats+1 || roads == 0 {
		return errors.New("junction arrays don't match")
	}
	if len(g.Metres) != roads || len(g.Kind) != roads || len(g.Lane) != roads || len(g.flags) != roads || len(g.name) != roads || len(g.lineStart) != roads+1 {
		return errors.New("road arrays don't match")
	}
	if g.FirstRoad[0] != 0 || int(g.FirstRoad[lats]) != roads || g.lineStart[0] != 0 ||
		int(g.lineStart[roads]) != len(g.lineLat) || len(g.lineLat) != len(g.lineLon) {
		return errors.New("array ends don't match")
	}
	for i := 0; i < lats; i++ {
		if g.FirstRoad[i] > g.FirstRoad[i+1] {
			return errors.New("junctions are out of order")
		}
	}
	for r := 0; r < roads; r++ {
		if g.To[r] < 0 || int(g.To[r]) >= lats || g.name[r] < 0 || int(g.name[r]) >= len(g.names) ||
			g.Kind[r] > Residential || g.lineStart[r+1]-g.lineStart[r] < 2 {
			return fmt.Errorf("road %d is broken", r)
		}
	}
	return nil
}

func (g *Graph) Roads() int     { return len(g.To) }
func (g *Graph) Junctions() int { return len(g.Points) }

func (g *Graph) Name(road int32) string      { return g.names[g.name[road]] }
func (g *Graph) OneWay(road int32) bool      { return g.flags[road]&flagOneWay != 0 }
func (g *Graph) BesideMajor(road int32) bool { return g.flags[road]&flagBesideMajor != 0 }

// Copy is true for a piece of a public road that belongs to a lane. It leads from the gate to the next junction.
func (g *Graph) Copy(road int32) bool { return g.flags[road]&flagCopy != 0 }

// Line gives the shape of a road as latitude and longitude, in driving order.
func (g *Graph) Line(road int32) (lat, lon []int32) {
	a, b := g.lineStart[road], g.lineStart[road+1]
	return g.lineLat[a:b], g.lineLon[a:b]
}

// Point2 is a latitude and longitude in degrees.
type Point2 struct{ Lat, Lon float64 }

// Middle gives the point halfway along a road.
func (g *Graph) Middle(road int32) Point2 {
	lat, lon := g.Line(road)
	east := math.Cos(float64(lat[0]) / 1e6 * math.Pi / 180)
	step := func(i int) float64 {
		return math.Hypot(float64(lat[i]-lat[i-1]), float64(lon[i]-lon[i-1])*east)
	}
	var total float64
	for i := 1; i < len(lat); i++ {
		total += step(i)
	}
	left := total / 2
	for i := 1; i < len(lat); i++ {
		s := step(i)
		if s > 0 && left <= s {
			part := left / s
			return Point2{(float64(lat[i-1]) + part*float64(lat[i]-lat[i-1])) / 1e6, (float64(lon[i-1]) + part*float64(lon[i]-lon[i-1])) / 1e6}
		}
		left -= s
	}
	return Point2{float64(lat[0]) / 1e6, float64(lon[0]) / 1e6}
}
