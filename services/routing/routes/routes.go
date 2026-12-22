// Package routes finds up to five clearly different routes for one trip (CP-09).
package routes

import (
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

const (
	Most        = 5
	sameRoute   = 0.80 // drop a route that shares more than this with a better one
	clearGain   = 0.05 // "better" means at least 5% better
	maxShared   = 0.70 // docs/decisions.md, D6
	maxBeside   = 0.70
	besideWidth = 50.0 // metres
)

var ErrNoRoute = errors.New("there is no driving route between these places")

type Totals [costs.Count]float64

// Change compares a route with the fastest one. -0.10 means 10% less.
type Change struct {
	Time, PM25, Fumes, Crashes, Noise float64
	Shared                            float64 // share of this route's length on the fastest route's roads
	Beside                            float64 // share within 50 m of the fastest route
	Different                         bool    // not just the same road, or the service road beside it
}

type Route struct {
	Label  string
	Roads  []int32
	Metres float64
	Totals Totals
	Change Change
	Stops  []graph.Point2 // for the Google Maps link
}

// lean says how much a search cares about each cost. What is left over goes to time.
type lean struct {
	label  string
	weight Totals
}

var leans = []lean{
	{"Cleaner air", Totals{costs.Soot: 0.5, costs.PMA: 0.2}},
	{"Fewer crashes", Totals{costs.Crashes: 0.7}},
	{"Quieter", Totals{costs.Noisy: 0.7}},
	{"Balanced", Totals{costs.Soot: 0.2, costs.PMA: 0.1, costs.Crashes: 0.25, costs.Noisy: 0.2}},
}

type Finder struct {
	Graph *graph.Graph
	Pool  *pool.Pool

	spare sync.Pool // used cost lists, 600 KB each. Using them again saves the garbage collector a lot of work
}

// Find returns the fastest route first. `limit` is the most extra time allowed: 0.10 means 10% longer.
func (f *Finder) Find(ctx context.Context, t *costs.Table, start, end int32, limit float64) ([]Route, error) {
	_, step := otel.Tracer("saafroute").Start(ctx, "find the fastest route")
	first := search.AStar(search.Problem{Graph: f.Graph, Cost: t.Time, Start: start, End: end, PerMetre: t.PerMetre})
	step.End()
	if !first.Found || len(first.Roads) == 0 {
		return nil, ErrNoRoute
	}
	fastest := f.measure("Fastest", first.Roads, t)

	// Search again with each lean, fully and at half strength. These don't depend on each other, so they
	// run side by side in the pool.
	_, step = otel.Tracer("saafroute").Start(ctx, "search with other priorities")
	defer step.End() // ending it twice is fine
	found := make([][]int32, 2*len(leans))
	var wait sync.WaitGroup
	for i := range found {
		l, strength := leans[i%len(leans)], 1.0
		if i >= len(leans) {
			strength = 0.5
		}
		wait.Add(1)
		err := f.Pool.Submit(func() {
			defer wait.Done()
			if ctx.Err() != nil { // the user has gone, so don't waste work
				return
			}
			space, _ := f.spare.Get().(*[]float64)
			if space == nil {
				space = new([]float64)
			}
			defer f.spare.Put(space)
			cost, timeWeight := blend(*space, t, fastest.Totals, l.weight, strength)
			*space = cost
			found[i] = search.AStar(search.Problem{Graph: f.Graph, Cost: cost, Start: start, End: end,
				PerMetre: timeWeight * t.PerMetre}).Roads
		})
		if err != nil {
			wait.Done()
			wait.Wait()
			return nil, err
		}
	}
	wait.Wait()
	step.End()
	if ctx.Err() != nil {
		return nil, ctx.Err()
	}

	_, compared := otel.Tracer("saafroute").Start(ctx, "compare the routes")
	defer compared.End()
	near := f.newCorridor(fastest.Roads)
	kept := []Route{fastest}
	for i, roads := range found {
		if len(kept) == Most || slices.ContainsFunc(kept, func(k Route) bool { return f.shared(k.Roads, roads) > sameRoute }) {
			continue
		}
		r := f.measure(leans[i%len(leans)].label, roads, t)
		r.Change = f.compare(fastest, r, near)
		c := r.Change
		if c.Time <= limit && min(c.PM25, c.Fumes, c.Crashes, c.Noise) <= -clearGain {
			r.Label = honest(r.Label, c)
			kept = append(kept, r)
		}
	}
	for i := range kept {
		kept[i].Stops = f.stops(kept[i])
	}
	return kept, nil
}

// honest checks that a route deserves its name. A search that leans towards clean air can find a route that is
// only quieter. Then we name it after the thing it improves most.
func honest(label string, c Change) string {
	air := min(c.Fumes, c.PM25)
	better := 0
	for _, v := range []float64{air, c.Crashes, c.Noise} {
		if v <= -clearGain {
			better++
		}
	}
	deserved := map[string]bool{"Cleaner air": air <= -clearGain, "Fewer crashes": c.Crashes <= -clearGain,
		"Quieter": c.Noise <= -clearGain, "Balanced": better >= 2}
	if deserved[label] {
		return label
	}
	switch min(air, c.Crashes, c.Noise) {
	case air:
		return "Cleaner air"
	case c.Crashes:
		return "Fewer crashes"
	default:
		return "Quieter"
	}
}

// blend makes one cost per road (plan, section 3.5):
//
//	wt x minutes/T + wa x air/A + ws x crashes/R + wn x noise/N
//
// Dividing by the fastest route's totals turns minutes and crashes into plain numbers that can be added.
// It also returns wt/T, which A* needs for its estimate. The result goes into `cost` if it is long enough.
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
	return cost, scale[costs.Minutes]
}

func (f *Finder) measure(label string, roads []int32, t *costs.Table) Route {
	r := Route{Label: label, Roads: roads}
	for _, road := range roads {
		r.Metres += float64(f.Graph.Metres[road])
		for i := range r.Totals {
			r.Totals[i] += float64(t.Of[i][road])
		}
	}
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
	change := func(i int) float64 {
		if fastest.Totals[i] == 0 {
			return 0
		}
		return r.Totals[i]/fastest.Totals[i] - 1
	}
	c := Change{
		Time: change(costs.Minutes),
		// Two published factors each. Take the worse one, so we only claim what both agree on (plan, 3.6).
		PM25:    max(change(costs.PMA), change(costs.PMB)),
		Fumes:   max(change(costs.Soot), change(costs.Ultrafine)),
		Crashes: change(costs.Crashes), Noise: change(costs.Noisy),
		Shared: f.shared(fastest.Roads, r.Roads), Beside: near.share(f.Graph, r.Roads),
	}
	c.Different = c.Shared < maxShared && c.Beside < maxBeside
	return c
}

// stops picks up to three points that keep Google Maps on our route, near 1/4, 1/2 and 3/4 of the way. Each
// is the middle of an ordinary two-way road, because on a highway Google can pick the wrong side (D11).
func (f *Finder) stops(r Route) []graph.Point2 {
	var chosen []int
	for _, part := range []float64{0.25, 0.5, 0.75} {
		best, bestGap, done := -1, 0.12*r.Metres, 0.0
		for i, road := range r.Roads {
			m := float64(f.Graph.Metres[road])
			gap := math.Abs(done + m/2 - part*r.Metres)
			done += m
			if m >= 40 && gap <= bestGap && !f.Graph.OneWay(road) && !f.Graph.BesideMajor(road) && f.Graph.Kind[road] != graph.Major {
				best, bestGap = i, gap
			}
		}
		if best >= 0 && !slices.Contains(chosen, best) {
			chosen = append(chosen, best)
		}
	}
	out := make([]graph.Point2, len(chosen))
	for i, c := range chosen {
		out[i] = f.Graph.Middle(r.Roads[c])
	}
	return out
}
