// Package costs holds the numbers that change: minutes, air, crashes and noise for every road.
package costs

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math"
	"sync/atomic"
	"time"

	"github.com/Aayush170605/SaafRoute/services/routing/graph"
	"github.com/Aayush170605/SaafRoute/services/routing/pack"
	"github.com/Aayush170605/SaafRoute/services/routing/search"
)

// India has no daylight saving, so a fixed zone is right all year and needs no time zone files.
var India = time.FixedZone("IST", 5*3600+30*60)

// What we add up along a route. All except Metres change with the traffic or the air, so they come from the cost file, in the
// order of names. The length never changes, so it comes from the map.
const (
	Minutes = iota
	PMA
	PMB
	Soot
	Ultrafine
	Crashes
	Noisy
	Metres
	Count
)

// Google Maps likes bigger roads more than their time explains. We saw that by hand on ten of our links: between two stops it took a
// longer way on a main road, although it said itself that small streets were quicker. How much more is a guess (docs/decisions.md, D42).
var likesBig = map[uint8]float64{graph.Major: 1, graph.Arterial: 1.1, graph.Residential: 1.4}

var names = [Metres]string{"minutes", "pm_a", "pm_b", "soot", "ultrafine", "crashes", "noisy"}

// Table has one cost array for each factor, for one traffic state.
type Table struct {
	Of       [Count][]float32
	Time     []float64 // the same as Of[Minutes], ready for the search
	App      []float64 // what each road seems to cost Google Maps, see likesBig
	PerMetre float64   // fewest minutes per straight metre, for A*
	Straight float64   // least length per straight metre: 1, or a little less because positions are rounded
	Closed   []uint8   // 1 for a road that is closed now. The same list for every traffic state. Empty: none is closed
}

func (t *Table) IsClosed(road int32) bool { return t.Closed != nil && t.Closed[road] != 0 }

type Snapshot struct {
	Version  int64
	Created  time.Time
	PM25     float64
	PM25Time string // empty if there was never a real reading
	tables   map[string]*Table
	weekday  []string
	weekend  []string
}

// Load refuses costs made for another map, or with a value that would break the search.
func Load(data []byte, g *graph.Graph) (*Snapshot, error) {
	f, err := pack.Read(pack.Costs, data)
	if err != nil {
		return nil, err
	}
	var h struct {
		MapID            string `json:"map_id"`
		Version          int64
		Created          time.Time
		PM25             float64
		PM25Time         string `json:"pm25_time"`
		States           []string
		Weekday, Weekend []string
	}
	if err := json.Unmarshal(f.Header, &h); err != nil {
		return nil, err
	}
	if h.MapID != g.ID {
		return nil, fmt.Errorf("costs are for map %s, but we loaded map %s", h.MapID, g.ID)
	}
	s := &Snapshot{Version: h.Version, Created: h.Created, PM25: h.PM25, PM25Time: h.PM25Time,
		tables: map[string]*Table{}, weekday: h.Weekday, weekend: h.Weekend}
	closed := f.Bytes("closed")
	if closed != nil && len(closed) != g.Roads() {
		return nil, fmt.Errorf("closed has %d values for %d roads", len(closed), g.Roads())
	}
	if bytes.Count(closed, []byte{0}) == len(closed) {
		closed = nil
	}
	length := make([]float64, g.Roads())
	for i, v := range g.Metres {
		length[i] = float64(v)
	}
	straight := search.Bound(g, length)
	for _, state := range h.States {
		t := &Table{Closed: closed, Straight: straight}
		for i, name := range names {
			if i != Crashes {
				name += "_" + state
			}
			values := f.Floats(name)
			if len(values) != g.Roads() {
				return nil, fmt.Errorf("%s has %d values for %d roads", name, len(values), g.Roads())
			}
			for road, v := range values {
				if !(v >= 0) || math.IsInf(float64(v), 0) { // also catches "not a number"
					return nil, fmt.Errorf("%s is %v on road %d", name, v, road)
				}
			}
			t.Of[i] = values
		}
		t.Of[Metres] = g.Metres
		minutes := make([]float64, g.Roads())
		for i, v := range t.Of[Minutes] {
			minutes[i] = float64(v)
		}
		t.Time, t.PerMetre, t.App = minutes, search.Bound(g, minutes), make([]float64, g.Roads())
		for road := range t.App {
			t.App[road] = minutes[road] * likesBig[g.Kind[road]]
		}
		s.tables[state] = t
	}
	for _, day := range [][]string{s.weekday, s.weekend} {
		if len(day) != 24 {
			return nil, fmt.Errorf("expected 24 hours, got %d", len(day))
		}
		for _, state := range day {
			if s.tables[state] == nil {
				return nil, fmt.Errorf("no costs for traffic state %q", state)
			}
		}
	}
	return s, nil
}

// At gives the traffic state to expect at a time in India.
func (s *Snapshot) At(t time.Time) string {
	t = t.In(India)
	if day := t.Weekday(); day == time.Saturday || day == time.Sunday {
		return s.weekend[t.Hour()]
	}
	return s.weekday[t.Hour()]
}

func (s *Snapshot) Table(state string) *Table { return s.tables[state] }

// Store holds the newest snapshot. A request reads it once at the start and keeps using that one, so a
// change in the middle of a request can't mix old and new costs. No locks are needed.
type Store struct{ now atomic.Pointer[Snapshot] }

func (s *Store) Current() *Snapshot { return s.now.Load() }

// Offer switches to a snapshot if it is newer, and says whether it did.
func (s *Store) Offer(next *Snapshot) bool {
	for {
		old := s.now.Load()
		if old != nil && next.Version <= old.Version {
			return false
		}
		if s.now.CompareAndSwap(old, next) {
			return true
		}
	}
}
