// Package routes finds up to four routes for one trip: the fastest, the shortest, the quietest and the cleanest (CP-09).
package routes

import (
	"cmp"
	"context"
	"errors"
	"math"
	"slices"
	"sync"

	"go.opentelemetry.io/otel"

	"github.com/Aayush170605/SaafRoute/services/routing/costs"
	"github.com/Aayush170605/SaafRoute/services/routing/graph"
	"github.com/Aayush170605/SaafRoute/services/routing/pool"
	"github.com/Aayush170605/SaafRoute/services/routing/search"
)

// The four tags. They are the same words that people choose from when they tell us what matters to them. Each tag is given
// to exactly one route, and a route can have more than one.
const (
	Fastest  = "fastest"
	Shortest = "shortest"
	Quietest = "quietest"
	Cleanest = "cleanest"
)

const (
	Most        = 4    // one route for each tag
	clearGain   = 0.05 // at least 5% better counts. Less could be chance, because air and noise are estimates
	clearLength = 0.02 // length is measured, so less is enough
	sameRoad    = 0.80 // two routes that share more than this are nearly the same
	halvings    = 3    // how often we look for the strongest wish that still fits the time limit
	maxShared   = 0.70 // docs/decisions.md, D6
	maxBeside   = 0.70
	besideWidth = 50.0 // metres
	mostNames   = 2    // roads after "via"
	worthAName  = 0.05 // of the route
)

var ErrNoRoute = errors.New("there is no driving route between these places")

type Totals [costs.Count]float64

// Change compares a route with the fastest one. -0.10 means 10% less.
type Change struct {
	Time, Distance, PM25, Fumes, Crashes, Noise float64
	Shared                                      float64 // share of this route's length on the fastest route's roads
	Beside                                      float64 // share within 50 m of the fastest route
	Different                                   bool    // not just the same road, or the service road beside it
}

// Air is one number for PM2.5 and exhaust fumes, which count equally. A route with clearly more PM2.5 can never be the
// cleanest, however little of the rest it has.
func (c Change) Air() float64 {
	if c.PM25 >= clearGain {
		return math.Inf(1)
	}
	return (c.PM25 + c.Fumes) / 2
}

type Route struct {
	Tags   []string
	Roads  []int32
	Metres float64
	Totals Totals
	Change Change
	Stops  []graph.Point2 // for the Google Maps link
	Via    []string       // the roads that a person would name

	IntoClosed bool // Google Maps may drive into a road that we know is closed, and no stop prevents it
}

// A wish is what one search tries to have least of. At full strength it also cares a little about time, or it would drive in
// circles through quiet streets that cost nothing.
type wish struct {
	tag    string
	weight Totals
	value  func(Change) float64 // the number that decides who gets the tag. The lowest wins
	clear  float64              // but only if it beats the fastest route by this much
}

var wishes = []wish{
	{Shortest, Totals{costs.Metres: 1}, func(c Change) float64 { return c.Distance }, clearLength},
	{Quietest, Totals{costs.Noisy: 0.95}, func(c Change) float64 { return c.Noise }, clearGain},
	{Cleanest, Totals{costs.Soot: 0.25, costs.Ultrafine: 0.25, costs.PMA: 0.25, costs.PMB: 0.2}, Change.Air, clearGain},
}

type Finder struct {
	Graph *graph.Graph
	Pool  *pool.Pool

	spare sync.Pool // used cost lists, 800 KB each. Using them again saves the garbage collector a lot of work
}

// Trip is where somebody wants to drive.
type Trip struct{ Start, End graph.Door }

func (f *Finder) problem(t *costs.Table, trip Trip, cost []float64, perMetre float64) search.Problem {
	return search.Problem{Graph: f.Graph, Cost: cost, Closed: t.Closed, PerMetre: perMetre,
		Start: trip.Start.Junction, End: trip.End.Junction, Lanes: [2]int32{trip.Start.Lane, trip.End.Lane}}
}

// Find returns the fastest route first. `limit` is the most extra time allowed: 0.10 means 10% longer.
func (f *Finder) Find(ctx context.Context, t *costs.Table, trip Trip, limit float64) ([]Route, error) {
	_, step := otel.Tracer("saafroute").Start(ctx, "find the fastest route")
	first := search.AStar(f.problem(t, trip, t.Time, t.PerMetre))
	step.End()
	if !first.Found || len(first.Roads) == 0 {
		return nil, ErrNoRoute
	}
	found := make([]Route, 1+len(wishes))
	found[0] = f.measure(first.Roads, t)

	// One search for each wish. They don't depend on each other, so they run side by side in the pool.
	_, step = otel.Tracer("saafroute").Start(ctx, "search for the other tags")
	defer step.End() // ending it twice is fine
	near := f.newCorridor(first.Roads)
	err := f.sideBySide(len(wishes), func(i int) {
		found[i+1] = f.best(ctx, t, trip, limit, found[0], wishes[i], near)
	})
	if err != nil {
		return nil, err
	}
	step.End()
	if ctx.Err() != nil {
		return nil, ctx.Err()
	}

	kept := f.giveTags(found)
	fastest := kept[0] // a copy, because the job for the first route changes it while the others read it
	_, step = otel.Tracer("saafroute").Start(ctx, "choose stops for the map link")
	defer step.End()
	return kept, f.sideBySide(len(kept), func(i int) {
		kept[i].Stops, kept[i].IntoClosed = f.stops(t, trip, kept[i], fastest)
		kept[i].Via = f.via(kept[i])
	})
}

// via names the one or two roads that a person would say: "via Bellary Road". They carry the most of the route, in driving order.
// The map has no name for roads that tell people nothing, such as "3rd Cross Road" (services/environment/names.py).
func (f *Finder) via(r Route) []string {
	metres := map[string]float64{}
	var names []string // in driving order
	for _, road := range r.Roads {
		name := f.Graph.Name(road)
		if name == "" {
			continue
		}
		if metres[name] == 0 {
			names = append(names, name)
		}
		metres[name] += float64(f.Graph.Metres[road])
	}
	for len(names) > 0 {
		least := slices.MinFunc(names, func(a, b string) int { return cmp.Compare(metres[a], metres[b]) })
		if len(names) <= mostNames && metres[least] >= worthAName*r.Metres {
			break
		}
		names = slices.DeleteFunc(names, func(n string) bool { return n == least })
	}
	return names
}

// sideBySide runs the jobs in the pool and waits for all of them.
func (f *Finder) sideBySide(jobs int, do func(i int)) error {
	var wait sync.WaitGroup
	defer wait.Wait()
	for i := range jobs {
		wait.Add(1)
		err := f.Pool.Submit(func() {
			defer wait.Done()
			do(i)
		})
		if err != nil {
			wait.Done()
			return err
		}
	}
	return nil
}

// best finds the route that fulfils one wish as far as the time limit allows. The stronger the wish, the longer the route may
// become. So first try the full strength. If that takes too long, look for the strongest one that fits, halving the gap each time.
func (f *Finder) best(ctx context.Context, t *costs.Table, trip Trip, limit float64, fastest Route, w wish, near corridor) Route {
	space, _ := f.spare.Get().(*[]float64)
	if space == nil {
		space = new([]float64)
	}
	defer f.spare.Put(space)
	best, fits, tooLong := fastest, 0.0, 1.0
	for i, strength := 0, 1.0; i <= halvings && ctx.Err() == nil; i++ { // an error here means the user has gone
		cost, perMetre := blend(*space, t, fastest.Totals, w.weight, strength)
		*space = cost
		roads := search.AStar(f.problem(t, trip, cost, perMetre)).Roads
		r := f.measure(roads, t)
		r.Change = f.compare(fastest, r, near)
		if r.Change.Time > limit {
			tooLong = strength
		} else {
			fits = strength
			if w.value(r.Change) < w.value(best.Change) {
				best = r
			}
			if strength == 1 {
				break
			}
		}
		strength = (fits + tooLong) / 2
	}
	return best
}

// giveTags drops the routes we can do without, and gives every tag to one of the rest. The first route is the fastest.
func (f *Finder) giveTags(found []Route) []Route {
	for i := len(found) - 1; i > 0; i-- {
		rest := slices.Delete(slices.Clone(found), i, i+1)
		// Without tags of its own a route isn't needed. And two routes that are nearly the same road are hard to choose from,
		// so one is enough if it is about as good at everything.
		loss := lossWithout(found, rest)
		if loss == 0 || loss < 1 && slices.ContainsFunc(rest, func(r Route) bool { return f.nearlySame(r, found[i]) }) {
			found = rest
		}
	}
	found[0].Tags = []string{Fastest}
	for _, w := range wishes {
		i := w.winner(found)
		found[i].Tags = append(found[i].Tags, w.tag)
	}
	return found
}

// winner says which route gets the tag: the best one. But the fastest route keeps it if no other is clearly better.
func (w wish) winner(routes []Route) int {
	best := 0
	for i, r := range routes {
		if v := w.value(r.Change); v <= -w.clear && v < w.value(routes[best].Change) {
			best = i
		}
	}
	return best
}

// lossWithout says how much worse the winners get if only `rest` is left. 1 or more is a clear loss, 0 is none at all.
func lossWithout(all, rest []Route) float64 {
	loss := 0.0
	for _, w := range wishes {
		before, after := w.value(all[w.winner(all)].Change), w.value(rest[w.winner(rest)].Change)
		loss = max(loss, (after-before)/w.clear)
	}
	return loss
}

func (f *Finder) nearlySame(a, b Route) bool {
	return max(f.shared(a.Roads, b.Roads), f.shared(b.Roads, a.Roads)) > sameRoad
}

// blend makes one cost per road (plan, section 3.5), for example:
//
//	wt x minutes/T + wn x noisy minutes/N
//
// Dividing by the fastest route's totals turns minutes and metres into plain numbers that can be added. What the wish leaves
// over goes to time. It also returns the least that a straight metre costs, which A* needs for its estimate. The result goes
// into `cost` if it is long enough.
func blend(cost []float64, t *costs.Table, fastest Totals, weight Totals, strength float64) ([]float64, float64) {
	timeShare := 1.0
	var scale Totals
	for i, w := range weight {
		if w > 0 && fastest[i] > 0 { // leave a cost out if the fastest route has none of it
			timeShare -= w * strength
			scale[i] = w * strength / fastest[i]
		}
	}
	scale[costs.Minutes] = timeShare / fastest[costs.Minutes]
	if len(cost) != len(t.Time) {
		cost = make([]float64, len(t.Time))
	}
	clear(cost)
	for i, s := range scale {
		if s > 0 {
			for r, v := range t.Of[i] {
				cost[r] += s * float64(v)
			}
		}
	}
	return cost, scale[costs.Minutes]*t.PerMetre + scale[costs.Metres]*t.Straight
}

func (f *Finder) measure(roads []int32, t *costs.Table) Route {
	r := Route{Roads: roads}
	for _, road := range roads {
		for i := range r.Totals {
			r.Totals[i] += float64(t.Of[i][road])
		}
	}
	r.Metres = r.Totals[costs.Metres]
	return r
}

func (f *Finder) shared(first, second []int32) float64 {
	on := make(map[int32]bool, len(first))
	for _, r := range first {
		on[r] = true
	}
	var both, all float64
	for _, r := range second {
		m := float64(f.Graph.Metres[r])
		all += m
		if on[r] {
			both += m
		}
	}
	return both / all
}

func (f *Finder) compare(fastest, r Route, near corridor) Change {
	c := f.changes(fastest, r)
	c.Shared, c.Beside = f.shared(fastest.Roads, r.Roads), near.share(f.Graph, r.Roads)
	c.Different = c.Shared < maxShared && c.Beside < maxBeside
	return c
}

// changes only compares the totals.
func (f *Finder) changes(fastest, r Route) Change {
	change := func(i int) float64 {
		if fastest.Totals[i] == 0 {
			return 0
		}
		return r.Totals[i]/fastest.Totals[i] - 1
	}
	return Change{
		Time: change(costs.Minutes), Distance: change(costs.Metres),
		// Two published factors each. Take the worse one, so we only claim what both agree on (plan, 3.6).
		PM25:    max(change(costs.PMA), change(costs.PMB)),
		Fumes:   max(change(costs.Soot), change(costs.Ultrafine)),
		Crashes: change(costs.Crashes), Noise: change(costs.Noisy),
	}
}
