package search

import (
	"sync"

	"github.com/Aayush170605/SaafRoute/services/routing/graph"
)

// state is the notes one search keeps about each junction.
//
// Clearing 32,000 junctions before every search would take longer than many searches. So each search has
// a number, and a note only counts if it carries the current number. Old notes are simply ignored.
type state struct {
	cost    []float64 // cheapest known cost from the start
	via     []int32   // the road we arrived on
	reached []uint32  // the search that last reached this junction
	done    []uint32  // the search that last finished it
	number  uint32
	queue   queue
}

func (s *state) reach(j int32, cost float64, via int32) {
	s.cost[j], s.via[j], s.reached[j] = cost, via, s.number
}
func (s *state) finish(j int32)         { s.done[j] = s.number }
func (s *state) isReached(j int32) bool { return s.reached[j] == s.number }
func (s *state) isDone(j int32) bool    { return s.done[j] == s.number }

// trace walks back from the end to the start, then puts the roads in driving order.
func (s *state) trace(g *graph.Graph, start, end int32) []int32 {
	var roads []int32
	for j := end; j != start; j = g.From[s.via[j]] {
		roads = append(roads, s.via[j])
	}
	for a, b := 0, len(roads)-1; a < b; a, b = a+1, b-1 {
		roads[a], roads[b] = roads[b], roads[a]
	}
	return roads
}

// spare keeps used notes for the next search, so we don't create megabytes of garbage per request.
var spare sync.Pool

func borrow(junctions int) *state {
	s, ok := spare.Get().(*state)
	if !ok || len(s.cost) != junctions || s.number == ^uint32(0) {
		s = &state{cost: make([]float64, junctions), via: make([]int32, junctions),
			reached: make([]uint32, junctions), done: make([]uint32, junctions)}
	}
	s.number++
	s.queue = s.queue[:0]
	return s
}

func giveBack(s *state) { spare.Put(s) }

// queue is a binary heap: the item with the lowest priority is always first. Adding or removing one item
// takes about log2(n) steps. Go's container/heap does the same, but is slower because it uses interfaces.
type item struct {
	priority float64
	junction int32
}
type queue []item

func (q *queue) push(x item) {
	*q = append(*q, x)
	h := *q
	i := len(h) - 1
	for i > 0 {
		parent := (i - 1) / 2
		if h[parent].priority <= x.priority {
			break
		}
		h[i] = h[parent]
		i = parent
	}
	h[i] = x
}

func (q *queue) pop() item {
	h := *q
	top, last := h[0], h[len(h)-1]
	h = h[:len(h)-1]
	*q = h
	if len(h) == 0 {
		return top
	}
	i := 0
	for {
		child := 2*i + 1
		if child >= len(h) {
			break
		}
		if child+1 < len(h) && h[child+1].priority < h[child].priority {
			child++
		}
		if h[child].priority >= last.priority {
			break
		}
		h[i] = h[child]
		i = child
	}
	h[i] = last
	return top
}
