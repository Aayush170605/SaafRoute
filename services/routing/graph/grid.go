package graph

import "math"

// grid cuts the map into squares and remembers which junctions are in each one. To find the nearest
// junction we look in the square around the place, then in wider and wider rings.
type grid struct {
	south, west float64 // degrees
	rows, cols  int
	first       []int32 // junctions in square s are items[first[s]:first[s+1]]
	items       []int32
}

const cell = 0.002 // degrees, about 220 m

func newGrid(lat, lon []int32) *grid {
	minLat, maxLat, minLon, maxLon := lat[0], lat[0], lon[0], lon[0]
	for i := range lat {
		minLat, maxLat = min(minLat, lat[i]), max(maxLat, lat[i])
		minLon, maxLon = min(minLon, lon[i]), max(maxLon, lon[i])
	}
	g := &grid{south: float64(minLat) / 1e6, west: float64(minLon) / 1e6}
	g.rows = int(float64(maxLat-minLat)/1e6/cell) + 1
	g.cols = int(float64(maxLon-minLon)/1e6/cell) + 1

	// Count the junctions in each square, turn the counts into start positions, then fill them in.
	square := make([]int, len(lat))
	g.first = make([]int32, g.rows*g.cols+1)
	for i := range lat {
		r, c := g.place(float64(lat[i])/1e6, float64(lon[i])/1e6)
		square[i] = r*g.cols + c
		g.first[square[i]+1]++
	}
	for s := 1; s < len(g.first); s++ {
		g.first[s] += g.first[s-1]
	}
	next := append([]int32(nil), g.first...)
	g.items = make([]int32, len(lat))
	for i, s := range square {
		g.items[next[s]] = int32(i)
		next[s]++
	}
	return g
}

// place gives the square for a position. Positions off the map get the closest square on the edge.
func (g *grid) place(lat, lon float64) (row, col int) {
	row = int(math.Floor((lat - g.south) / cell))
	col = int(math.Floor((lon - g.west) / cell))
	return min(max(row, 0), g.rows-1), min(max(col, 0), g.cols-1)
}

func (g *grid) nearest(points []Point, lat, lon float64) (int32, float64) {
	here := At(lat, lon)
	row, col := g.place(lat, lon)
	best, bestGap := int32(-1), math.Inf(1)
	// The narrow side of a square in metres. East-west degrees shrink away from the equator.
	narrow := cell * math.Pi / 180 * earthRadius * math.Cos(lat*math.Pi/180) * 0.99
	for ring := 0; ring < max(g.rows, g.cols); ring++ {
		for r := row - ring; r <= row+ring; r++ {
			for c := col - ring; c <= col+ring; c++ {
				onRing := r == row-ring || r == row+ring || c == col-ring || c == col+ring
				if !onRing || r < 0 || r >= g.rows || c < 0 || c >= g.cols {
					continue
				}
				s := r*g.cols + c
				for _, j := range g.items[g.first[s]:g.first[s+1]] {
					if gap := Distance(here, points[j]); gap < bestGap {
						best, bestGap = j, gap
					}
				}
			}
		}
		// Anything in the next ring is at least this far away, so we can stop.
		if bestGap <= float64(ring)*narrow {
			break
		}
	}
	return best, bestGap
}
