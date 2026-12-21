package routes

import (
	"math"

	"github.com/Aayush170605/SaafRoute/services/routing/graph"
)

// corridor answers "how much of this route runs within 50 m of the fastest one?" (D4). A service road
// beside a highway shares no road with it, but it isn't a different route.
//
// The fastest route is stored as a point every 10 m, sorted into 50 m squares. A point is close if one of
// the nine squares around it holds a point within 50 m.
type corridor struct {
	squares map[[2]int32][][2]float64
	scale   float64 // metres per degree of longitude here
}

const metresPerDegree = 111195.0

func (f *Finder) newCorridor(roads []int32) corridor {
	lat, _ := f.Graph.Line(roads[0])
	c := corridor{squares: map[[2]int32][][2]float64{}, scale: metresPerDegree * math.Cos(float64(lat[0])/1e6*math.Pi/180)}
	c.walk(f.Graph, roads, 10, func(x, y, _ float64) {
		k := square(x, y)
		c.squares[k] = append(c.squares[k], [2]float64{x, y})
	})
	return c
}

func square(x, y float64) [2]int32 {
	return [2]int32{int32(math.Floor(x / besideWidth)), int32(math.Floor(y / besideWidth))}
}

// walk visits the middle of every short step along the roads.
func (c corridor) walk(g *graph.Graph, roads []int32, step float64, visit func(x, y, metres float64)) {
	for _, road := range roads {
		lat, lon := g.Line(road)
		for i := 1; i < len(lat); i++ {
			x0, y0 := float64(lon[i-1])/1e6*c.scale, float64(lat[i-1])/1e6*metresPerDegree
			x1, y1 := float64(lon[i])/1e6*c.scale, float64(lat[i])/1e6*metresPerDegree
			length := math.Hypot(x1-x0, y1-y0)
			n := max(1, int(math.Ceil(length/step)))
			for s := range n {
				part := (float64(s) + 0.5) / float64(n)
				visit(x0+(x1-x0)*part, y0+(y1-y0)*part, length/float64(n))
			}
		}
	}
}

func (c corridor) share(g *graph.Graph, roads []int32) float64 {
	var near, all float64
	c.walk(g, roads, 20, func(x, y, metres float64) {
		all += metres
		if c.close(x, y) {
			near += metres
		}
	})
	if all == 0 {
		return 0
	}
	return near / all
}

func (c corridor) close(x, y float64) bool {
	k := square(x, y)
	for dx := int32(-1); dx <= 1; dx++ {
		for dy := int32(-1); dy <= 1; dy++ {
			for _, p := range c.squares[[2]int32{k[0] + dx, k[1] + dy}] {
				if math.Hypot(p[0]-x, p[1]-y) <= besideWidth {
					return true
				}
			}
		}
	}
	return false
}
