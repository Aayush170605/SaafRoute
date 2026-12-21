"""Find different routes for one trip and compare them.

The roads are kept as plain arrays, one entry per road segment. That makes a search take about
20 milliseconds. (Phase 2 rewrites this part in Go, with Aayush's own Dijkstra and A*.)
"""
from dataclasses import dataclass

import geopandas as gpd
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from . import config

FACTORS = ("pm_a", "pm_b", "soot", "ultrafine", "crashes", "noisy_minutes")
# What each search leans towards, as shares that add up to 1. The rest goes to time.
LEANS = {
    "Cleaner air": {"soot": 0.5, "pm_a": 0.2},
    "Fewer crashes": {"crashes": 0.7},
    "Quieter": {"noisy_minutes": 0.7},
    "Balanced": {"soot": 0.2, "pm_a": 0.1, "crashes": 0.25, "noisy_minutes": 0.2},
}
STRENGTHS = (1.0, 0.5)          # try each lean fully, then at half strength


@dataclass
class Route:
    label: str
    edges: np.ndarray           # segment numbers, in driving order
    totals: dict


class RoadMap:
    def __init__(self, junctions, edges):
        self.edges = edges
        self.lines = edges.geometry.to_numpy()
        self.lines_metres = edges.geometry.to_crs(config.METRES).to_numpy()
        number = {osm_id: i for i, osm_id in enumerate(junctions["osmid"])}
        self.start = edges["u"].map(number).to_numpy()
        self.end = edges["v"].map(number).to_numpy()
        self.size = len(junctions)
        self.metres = edges["length"].to_numpy()
        self.crashes = edges["crash_risk"].to_numpy()
        self.signal = edges["ends_at_signal"].to_numpy()
        self.kind = edges["road_type"].to_numpy()
        # A service road beside a highway has the highway's air and noise, whatever its tag says.
        self.air_kind = np.where(edges["beside_major"], "major", self.kind)
        points = gpd.GeoSeries(gpd.points_from_xy(junctions["x"], junctions["y"]), crs=4326).to_crs(config.METRES)
        self.points = np.column_stack([points.x, points.y])
        self.finder = cKDTree(self.points)

    def nearest(self, lat, lon):
        """-> (junction number, metres away)"""
        point = gpd.GeoSeries(gpd.points_from_xy([lon], [lat]), crs=4326).to_crs(config.METRES)
        gap, junction = self.finder.query([point.x[0], point.y[0]])
        return int(junction), float(gap)

    def costs(self, speed):
        """Minutes, air, crashes and noise on every segment, for one set of speeds."""
        def by(kinds, values):
            return np.select([kinds == k for k in values], [float(v) for v in values.values()])
        minutes = self.metres / 1000 / by(self.kind, speed) * 60 + self.signal * config.SIGNAL_MINUTES
        return {
            "minutes": minutes,
            "pm_a": minutes * by(self.air_kind, config.PM_A),
            "pm_b": minutes * by(self.air_kind, config.PM_B),
            "soot": minutes * by(self.air_kind, config.SOOT),
            "ultrafine": minutes * by(self.air_kind, config.ULTRAFINE),
            "crashes": self.crashes,
            "noisy_minutes": minutes * by(self.air_kind, config.NOISY),
        }

    def cheapest(self, start, end, cost):
        """Segment numbers of the cheapest route, or None if there is no way through."""
        # Two roads can join the same two junctions. Sort by cost and keep the cheaper one.
        order = np.lexsort((cost, self.end, self.start))
        a, b = self.start[order], self.end[order]
        first = np.ones(len(order), dtype=bool)
        first[1:] = (a[1:] != a[:-1]) | (b[1:] != b[:-1])
        keep = order[first]
        a, b = self.start[keep], self.end[keep]
        graph = csr_matrix((cost[keep], (a, b)), shape=(self.size, self.size))
        _, previous = dijkstra(graph, indices=start, return_predecessors=True)
        path, here = [], end
        while here != start:
            before = previous[here]
            if before < 0:
                return None
            path.append((before, here))
            here = before
        key = a.astype(np.int64) * self.size + b       # already sorted, so searching is fast
        wanted = np.array([p * self.size + q for p, q in reversed(path)], dtype=np.int64)
        return keep[np.searchsorted(key, wanted)]

    def totals(self, route, costs):
        result = {name: float(values[route].sum()) for name, values in costs.items()}
        result["km"] = float(self.metres[route].sum() / 1000)
        return result

    def shared(self, first, second):
        """Share of the second route's length that uses the first route's roads."""
        return float(self.metres[np.intersect1d(first, second)].sum() / self.metres[second].sum())

    def beside(self, first, second):
        """Share of the second route that lies within 50 m of the first."""
        near = gpd.GeoSeries(self.lines_metres[first]).union_all().buffer(config.BESIDE_METRES)
        line = gpd.GeoSeries(self.lines_metres[second]).union_all()
        return float(line.intersection(near).length / line.length)

    def options(self, start, end, costs):
        """The fastest route first, then the routes that lean towards air, safety, quiet and balance."""
        quickest = self.cheapest(start, end, costs["minutes"])
        if quickest is None or len(quickest) == 0:
            return []
        base = self.totals(quickest, costs)
        found = [Route("Fastest", quickest, base)]
        for strength in STRENGTHS:
            for label, lean in LEANS.items():
                used = {f: w * strength for f, w in lean.items() if base[f] > 0}
                # Divide by the fastest route's total, so minutes and crashes can be added (plan, 3.5).
                cost = (1 - sum(used.values())) * costs["minutes"] / base["minutes"]
                for factor, weight in used.items():
                    cost = cost + weight * costs[factor] / base[factor]
                path = self.cheapest(start, end, cost)
                if not any(np.array_equal(path, r.edges) for r in found):
                    found.append(Route(label, path, self.totals(path, costs)))
        return found

    def compare(self, first, second):
        """How the second route differs, as changes from the first (-0.10 means 10% less)."""
        change = {f: (second.totals[f] / first.totals[f] - 1) if first.totals[f] > 0 else 0.0 for f in FACTORS}
        result = {
            "extra_time": second.totals["minutes"] / first.totals["minutes"] - 1,
            "shared": self.shared(first.edges, second.edges),
            # Two factors each for PM2.5 and fumes. Take the worse one, so both must agree (plan, 3.6).
            "pm25": max(change["pm_a"], change["pm_b"]),
            "fumes": max(change["soot"], change["ultrafine"]),
            "crashes": change["crashes"],
            "noise": change["noisy_minutes"],
        }
        result["better"] = [f for f in ("pm25", "fumes", "crashes", "noise") if result[f] <= -config.CLEAR_GAIN]
        # Measuring distance is slower, so only do it when the route could count as different.
        maybe = result["extra_time"] < config.MAX_EXTRA_TIME and result["shared"] < config.MAX_SHARED
        result["beside"] = self.beside(first.edges, second.edges) if maybe else None
        result["different"] = maybe and result["beside"] < config.MAX_BESIDE
        result["qualifies"] = result["different"] and bool(result["better"])
        return result
