package routes

import (
	"cmp"
	"math"
	"slices"

	"github.com/Aayush170605/SaafRoute/services/routing/costs"
	"github.com/Aayush170605/SaafRoute/services/routing/graph"
	"github.com/Aayush170605/SaafRoute/services/routing/search"
)

// A link to Google Maps can't carry our route. It can only name points, and Google drives the fastest way from one to the next.
// Every point in between is a stop on the phone, so there should be as few as possible (docs/decisions.md, D42).
const (
	mostStops  = 3    // Google shows no more than this in a phone's browser
	goodEnough = 0.90 // of the route's gain is kept: no more stops
	worthIt    = 0.10 // another stop must keep this much more of it
	apart      = 500  // metres between two stops
	tries      = 5    // places that we try for each stop
	triesShut  = 25   // the same, if the app would drive into a closed road. That is rare, and matters more
)

// stops picks the points that keep a map app on our route. The fastest route needs none, because that is what the app looks for
// anyway. The others need one where they leave the fastest way. We try a few places there, find out which way an app would drive,
// and keep the place that saves most of what the person chose this route for.
//
// The app may not know about a road that we closed an hour ago. So any route gets stops that lead it round that road. If none
// can, `intoClosed` is true, and the page warns people.
func (f *Finder) stops(t *costs.Table, trip Trip, ours, fastest Route) (points []graph.Point2, intoClosed bool) {
	along := make([]float64, len(ours.Roads)+1) // metres from the start to each road
	for i, road := range ours.Roads {
		along[i+1] = along[i] + float64(f.Graph.Metres[road])
	}
	app := mapApp{f: f, p: f.problem(t, trip, t.App, t.PerMetre), legs: map[[2]int32][]int32{}}
	app.p.Closed = nil
	way, kept, blocked := fastest.Roads, math.Inf(-1), false
	if t.Closed != nil {
		alone := app.drive(nil, nil)
		if blocked = closedOn(t, alone) > 0; blocked {
			way, kept = alone, f.keeps(t, ours, fastest, alone)
		}
	}
	if !blocked && slices.Contains(ours.Tags, Fastest) {
		return nil, false
	}

	var at []int // which roads of our route, in driving order
	for len(at) < mostStops && kept < goodEnough {
		var places []int
		for i, road := range ours.Roads {
			tooNear := slices.ContainsFunc(at, func(j int) bool { return math.Abs(along[i]-along[j]) < apart })
			if f.goodForAStop(road) && !tooNear && !slices.Contains(way, road) {
				places = append(places, i)
			}
		}
		some := min(tries, len(places))
		if closedOn(t, way) > 0 {
			f.nearestFirst(places, ours.Roads, way[slices.IndexFunc(way, t.IsClosed)])
			some = min(triesShut, len(places))
			places = places[:some]
		}
		best, enough := -1, kept
		if len(at) > 0 {
			enough += worthIt
		}
		for n := range some {
			i := places[(2*n+1)*len(places)/(2*some)] // spread out evenly
			now := app.drive(ours.Roads, with(at, i))
			if k := f.keeps(t, ours, fastest, now); k > enough {
				best, enough, way = i, k, now
			}
		}
		if best < 0 {
			break
		}
		at, kept = with(at, best), enough
	}
	if kept < 0 || kept == 0 && !blocked {
		return nil, blocked // no stop helps
	}
	for _, i := range at {
		points = append(points, f.Graph.Middle(ours.Roads[i]))
	}
	return points, false
}

// keeps says how much of a route's gain is left if somebody drives another way: 1 is all of it, 0 is none. Less than 0 means that
// this way goes over closed roads.
func (f *Finder) keeps(t *costs.Table, ours, fastest Route, way []int32) float64 {
	if closed := closedOn(t, way); closed > 0 {
		return -float64(closed)
	}
	if slices.Contains(ours.Tags, Fastest) {
		return 1
	}
	other, sum := f.changes(fastest, f.measure(way, t)), 0.0
	for _, w := range wishes {
		if slices.Contains(ours.Tags, w.tag) {
			sum += min(max(w.value(other)/w.value(ours.Change), 0), 1)
		}
	}
	return sum / float64(len(ours.Tags))
}

func closedOn(t *costs.Table, way []int32) (count int) {
	for _, road := range way {
		if t.IsClosed(road) {
			count++
		}
	}
	return count
}

// nearestFirst sorts these places on our roads by how far they are from one road.
func (f *Finder) nearestFirst(places []int, ours []int32, road int32) {
	middle := func(road int32) graph.Point { m := f.Graph.Middle(road); return graph.At(m.Lat, m.Lon) }
	it := middle(road)
	slices.SortFunc(places, func(i, j int) int {
		return cmp.Compare(graph.Distance(middle(ours[i]), it), graph.Distance(middle(ours[j]), it))
	})
}

func with(at []int, i int) []int {
	more := append(slices.Clone(at), i)
	slices.Sort(more)
	return more
}

// goodForAStop is true for an ordinary two-way road. On a highway the app can pick the wrong side and turn round (D11).
func (f *Finder) goodForAStop(road int32) bool {
	g := f.Graph
	return g.Metres[road] >= 40 && !g.OneWay(road) && !g.BesideMajor(road) && g.Kind[road] != graph.Major && g.Lane[road] == 0
}

// mapApp drives like Google Maps: the fastest way to the first stop, then the fastest way to the next one.
type mapApp struct {
	f    *Finder
	p    search.Problem
	legs map[[2]int32][]int32 // what it has found, so that no part is searched twice
}

// drive gives the roads it takes if it has to go past these roads of our route.
func (a mapApp) drive(ours []int32, at []int) []int32 {
	var way []int32
	from := a.p.Start
	for _, i := range at {
		way = append(append(way, a.leg(from, a.f.Graph.From[ours[i]])...), ours[i])
		from = a.f.Graph.To[ours[i]]
	}
	return append(way, a.leg(from, a.p.End)...)
}

func (a mapApp) leg(from, to int32) []int32 {
	roads, known := a.legs[[2]int32{from, to}]
	if !known {
		a.p.Start, a.p.End = from, to
		roads = search.AStar(a.p).Roads
		a.legs[[2]int32{from, to}] = roads
	}
	return roads
}
