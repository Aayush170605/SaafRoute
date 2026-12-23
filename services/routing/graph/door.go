package graph

import "math"

// Door is where a trip joins the road map.
type Door struct {
	Road     int32   // the road beside the place
	Junction int32   // the end of it where the search starts or stops
	Lane     int32   // the group of private lanes that the road is in, or 0 on a public road
	Metres   float64 // from the place to the road, in a straight line
}

// A metre away from the road counts as much as twenty metres on it. So a trip starts on the road beside the place, and not on
// another one that has a junction near by but a wall in between. If two roads are about as close, which happens where a flyover
// passes over a street, it takes the one that soon reaches a junction.
const offRoad = 20

// Leave finds where a trip from this place starts, and Arrive where a trip to it ends. On a one-way road that isn't the same: you
// can only leave towards its end, and only arrive from its start.
func (g *Graph) Leave(lat, lon float64) Door  { return g.door(lat, lon, true) }
func (g *Graph) Arrive(lat, lon float64) Door { return g.door(lat, lon, false) }

func (g *Graph) door(lat, lon float64, leaving bool) Door {
	best, bestScore := Door{Road: -1, Junction: -1, Metres: math.Inf(1)}, math.Inf(1)
	row, col := g.squares.place(lat, lon)
	// The narrow side of a square in metres. East-west degrees shrink away from the equator.
	narrow := cell * metresPerDegree * math.Cos(lat*math.Pi/180) * 0.99
	for ring := range max(g.squares.rows, g.squares.cols) {
		if float64(ring-1)*narrow*offRoad > bestScore {
			break // everything from here on is farther away than that
		}
		g.squares.ring(row, col, ring, func(road int32) {
			gap, along := g.closest(road, lat, lon)
			d := Door{road, g.From[road], g.Lane[road], gap}
			if leaving {
				d.Junction, along = g.To[road], float64(g.Metres[road])-along
			}
			score := offRoad*gap + along
			if d.Lane != 0 {
				score++ // where a lane meets a public road both are 0 metres away. Then take the public one
			}
			if score < bestScore {
				best, bestScore = d, score
			}
		})
	}
	return best
}

const metresPerDegree = earthRadius * math.Pi / 180

// closest gives the metres from a place to a road, and how far along the road that point is.
func (g *Graph) closest(road int32, lat, lon float64) (gap, along float64) {
	lats, lons := g.Line(road)
	east := metresPerDegree * math.Cos(lat*math.Pi/180)
	at := func(i int) (x, y float64) { // metres from the place
		return (float64(lons[i])/1e6 - lon) * east, (float64(lats[i])/1e6 - lat) * metresPerDegree
	}
	gap = math.Inf(1)
	done := 0.0
	x0, y0 := at(0)
	for i := 1; i < len(lats); i++ {
		x1, y1 := at(i)
		dx, dy := x1-x0, y1-y0
		length := math.Hypot(dx, dy)
		part := 0.0 // of this straight piece, where it comes closest to the place
		if length > 0 {
			part = min(max(-(x0*dx+y0*dy)/(length*length), 0), 1)
		}
		if d := math.Hypot(x0+part*dx, y0+part*dy); d < gap {
			gap, along = d, done+part*length
		}
		done += length
		x0, y0 = x1, y1
	}
	return gap, along
}
