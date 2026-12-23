package testmap

import (
	"encoding/binary"
	"encoding/json"
	"math"
	"testing"

	"github.com/Aayush170605/SaafRoute/services/routing/graph"
	"github.com/Aayush170605/SaafRoute/services/routing/pack"
)

// Costs makes a small, sensible cost file for the test map: start speeds and the published factors by road
// type. It has no real crash data, because that file's licence is unclear. `closed` are roads that nobody may use.
func Costs(t testing.TB, g *graph.Graph, version int64, closed ...int32) []byte {
	t.Helper()
	type array struct {
		Name   string `json:"name"`
		Type   string `json:"type"`
		Length int    `json:"length"`
	}
	var listed []array
	var body []byte
	add := func(name string, value func(road, kind int) float64) {
		listed = append(listed, array{name, "f4", g.Roads()})
		for r := range g.Roads() {
			body = binary.LittleEndian.AppendUint32(body, math.Float32bits(float32(value(r, int(g.Kind[r])))))
		}
	}
	add("crashes", func(r, k int) float64 { return float64(g.Metres[r]) / 1000 * [3]float64{0.86, 0.25, 0.02}[k] })
	for state, speed := range map[string][3]float64{"quiet": {50, 35, 25}, "usual": {21, 15, 11}, "jammed": {14, 14, 14}} {
		minutes := func(r, k int) float64 { return float64(g.Metres[r]) / 1000 / speed[k] * 60 }
		for name, factor := range map[string][3]float64{"minutes": {1, 1, 1}, "pm_a": {1.54, 1.29, 1}, "pm_b": {1.70, 1.45, 1},
			"soot": {4.5, 2, 1}, "ultrafine": {2.7, 1.6, 1}, "noisy": {1, 1, 0}} {
			add(name+"_"+state, func(r, k int) float64 { return minutes(r, k) * factor[k] })
		}
	}
	listed = append(listed, array{"closed", "u1", g.Roads()})
	shut := make([]byte, g.Roads())
	for _, r := range closed {
		shut[r] = 1
	}
	body = append(body, shut...)
	day := make([]string, 24)
	for h := range day {
		day[h] = "usual"
	}
	weekday := append([]string(nil), day...)
	weekday[9], weekday[3] = "jammed", "quiet"
	header, err := json.Marshal(map[string]any{"map_id": g.ID, "version": version, "created": "2026-12-21T10:00:00+00:00",
		"pm25": 50, "pm25_time": "2026-12-21T15:00:00+05:30", "states": []string{"quiet", "usual", "jammed"},
		"weekday": weekday, "weekend": day, "arrays": listed})
	if err != nil {
		t.Fatal(err)
	}
	out := append([]byte(pack.Costs), binary.LittleEndian.AppendUint32(nil, uint32(len(header)))...)
	return append(append(out, header...), body...)
}
