// Package search finds the cheapest way through the road map.
//
// It has two algorithms that must always agree:
//   - Dijkstra is simple and easy to trust. It is our answer key.
//   - A* gives the same answer after looking at fewer junctions. It is what users get.
package search

import (
	"math"

	"github.com/Aayush170605/SaafRoute/services/routing/graph"
)

// Problem is one question: the cheapest way from Start to End when each road has this cost.
type Problem struct {
	Graph      *graph.Graph
	Cost       []float64 // cost of each road. Never negative.
	Start, End int32
	Closed     []uint8  // 1 for a road nobody may use now. Empty: all roads are open
	Lanes      [2]int32 // the groups of private lanes where the trip starts and ends. All other lanes are shut (graph.Lane)

	// PerMetre is a promise used only by A*: no road costs less than this for each metre of straight
	// line between its two ends. Bound works it out. Zero is always safe.
	PerMetre float64
}

type Result struct {
	Roads   []int32 // road numbers in driving order
	Cost    float64
	Found   bool
	Visited int // junctions we finished with. Shows how much work A* saves.
}

// Dijkstra spreads out from the start like water, always continuing from the junction that is
// cheapest to reach.
//
// Why it is correct: when we take a junction out of the queue, its cost is final. Any other way to it
// would have to go through a junction that is still in the queue. That one already costs at least as
// much, and roads never have a negative cost, so the other way can't be cheaper.
func Dijkstra(p Problem) Result {
	return run(p, func(int32) float64 { return 0 })
}

// AStar is Dijkstra with a sense of direction. It orders the queue by
//
//	cost so far + the least it could still cost to reach the end
//
// so it tries roads that head towards the end first. The second part, the estimate, is the straight
// line distance to the end times PerMetre.
//
// Why it is still correct: the estimate is never more than the real remaining cost, because no road is
// cheaper per straight metre than PerMetre, and a real route is never shorter than the straight line.
// If the estimate were too high, A* could throw away the best route and return a worse one.
//
// The estimate also never drops by more than the cost of the road just used (the triangle inequality).
// That is why each junction needs finishing only once, exactly as in Dijkstra.
func AStar(p Problem) Result {
	goal := p.Graph.Points[p.End]
	return run(p, func(j int32) float64 { return graph.Distance(p.Graph.Points[j], goal) * p.PerMetre })
}

// run is the loop both algorithms share. Only the estimate differs.
func run(p Problem, estimate func(int32) float64) Result {
	g := p.Graph
	s := borrow(g.Junctions())
	defer giveBack(s)

	s.reach(p.Start, 0, -1)
	s.queue.push(item{estimate(p.Start), p.Start})
	visited := 0

	for len(s.queue) > 0 {
		here := s.queue.pop().junction
		if s.isDone(here) {
			continue // an older, more expensive entry for a junction we already finished
		}
		s.finish(here)
		visited++
		if here == p.End {
			return Result{Roads: s.trace(g, p.Start, p.End), Cost: s.cost[here], Found: true, Visited: visited}
		}
		for road := g.FirstRoad[here]; road < g.FirstRoad[here+1]; road++ {
			next := g.To[road]
			if s.isDone(next) || (p.Closed != nil && p.Closed[road] != 0) || p.private(road) {
				continue
			}
			cost := s.cost[here] + p.Cost[road]
			if !s.isReached(next) || cost < s.cost[next] {
				s.reach(next, cost, road)
				s.queue.push(item{cost + estimate(next), next})
			}
		}
	}
	return Result{Visited: visited}
}

// private is true for a lane that this trip has no business in.
func (p *Problem) private(road int32) bool {
	lane := p.Graph.Lane[road]
	return lane != 0 && lane != p.Lanes[0] && lane != p.Lanes[1]
}

// Bound finds the largest safe PerMetre: the lowest cost per straight metre of any road.
//
// For time, this is the same as saying "nobody can go faster than the fastest road". It is trimmed very
// slightly so that rounding in the last decimal place can't make the estimate too high.
func Bound(g *graph.Graph, cost []float64) float64 {
	lowest := math.Inf(1)
	for road := range cost {
		straight := graph.Distance(g.Points[g.From[road]], g.Points[g.To[road]])
		if straight > 0 {
			lowest = min(lowest, cost[road]/straight)
		}
	}
	if math.IsInf(lowest, 1) {
		return 0
	}
	return lowest * (1 - 1e-9)
}
