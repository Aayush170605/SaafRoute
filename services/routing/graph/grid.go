package graph

import "math"

// grid cuts the map into squares and remembers which roads pass through each one. To find the nearest road we look in the
// square around the place, then in wider and wider rings.
type grid struct {
	south, west float64 // degrees
	rows, cols  int
	first       []int32 // the roads in square s are items[first[s]:first[s+1]]
	items       []int32
}

const cell = 0.002 // degrees, about 220 m

// newGrid leaves out the copies of public roads. The public road itself is already there.
func newGrid(g *Graph) *grid {
	minLat, maxLat, minLon, maxLon := g.lineLat[0], g.lineLat[0], g.lineLon[0], g.lineLon[0]
	for i := range g.lineLat {
		minLat, maxLat = min(minLat, g.lineLat[i]), max(maxLat, g.lineLat[i])
		minLon, maxLon = min(minLon, g.lineLon[i]), max(maxLon, g.lineLon[i])
	}
	s := &grid{south: float64(minLat) / 1e6, west: float64(minLon) / 1e6}
	s.rows = int(float64(maxLat-minLat)/1e6/cell) + 1
	s.cols = int(float64(maxLon-minLon)/1e6/cell) + 1

	// Count the roads in each square, turn the counts into start positions, then fill them in.
	s.first = make([]int32, s.rows*s.cols+1)
	each := func(visit func(square int, road int32)) {
		for road := range int32(g.Roads()) {
			if !g.Copy(road) {
				s.passes(g, road, func(square int) { visit(square, road) })
			}
		}
	}
	each(func(square int, _ int32) { s.first[square+1]++ })
	for i := 1; i < len(s.first); i++ {
		s.first[i] += s.first[i-1]
	}
	next := append([]int32(nil), s.first...)
	s.items = make([]int32, s.first[len(s.first)-1])
	each(func(square int, road int32) {
		s.items[next[square]] = road
		next[square]++
	})
	return s
}

// passes names every square that a road can touch: all those around each of its straight pieces.
func (s *grid) passes(g *Graph, road int32, visit func(square int)) {
	lat, lon := g.Line(road)
	last := -1
	for i := 1; i < len(lat); i++ {
		row0, col0 := s.place(float64(min(lat[i-1], lat[i]))/1e6, float64(min(lon[i-1], lon[i]))/1e6)
		row1, col1 := s.place(float64(max(lat[i-1], lat[i]))/1e6, float64(max(lon[i-1], lon[i]))/1e6)
		for r := row0; r <= row1; r++ {
			for c := col0; c <= col1; c++ {
				if square := r*s.cols + c; square != last {
					visit(square)
					last = square
				}
			}
		}
	}
}

// place gives the square for a position. Positions off the map get the closest square on the edge.
func (s *grid) place(lat, lon float64) (row, col int) {
	row = int(math.Floor((lat - s.south) / cell))
	col = int(math.Floor((lon - s.west) / cell))
	return min(max(row, 0), s.rows-1), min(max(col, 0), s.cols-1)
}

// ring visits the roads in all squares that are `far` steps away from this one.
func (s *grid) ring(row, col, far int, visit func(road int32)) {
	for r := max(row-far, 0); r <= min(row+far, s.rows-1); r++ {
		for c := max(col-far, 0); c <= min(col+far, s.cols-1); c++ {
			if r == row-far || r == row+far || c == col-far || c == col+far {
				square := r*s.cols + c
				for _, road := range s.items[s.first[square]:s.first[square+1]] {
					visit(road)
				}
			}
		}
	}
}
