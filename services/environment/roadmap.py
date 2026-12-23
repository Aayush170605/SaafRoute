"""The road map as plain arrays, one entry per road segment. That makes one search take about 20 milliseconds.

The Go service finds the routes people see. The search in here is only used to set the speeds and for the first test of the idea
(prototype/gate.py). It drives on public roads only. The lanes are carried along for the Go service.
"""
import geopandas as gpd
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from . import config


class RoadMap:
    def __init__(self, junctions, edges):
        if "lane" not in edges:                 # a map that was built without lanes (lanes.py)
            edges = edges.assign(lane=0, copy_of=-1)
        self.edges = edges
        self.lines = edges.geometry.to_numpy()
        self.lines_metres = edges.geometry.to_crs(config.METRES).to_numpy()
        number = {osm_id: i for i, osm_id in enumerate(junctions["osmid"])}
        self.start = edges["u"].map(number).to_numpy()
        self.end = edges["v"].map(number).to_numpy()
        self.size = len(junctions)
        self.lane = edges["lane"].to_numpy()                        # 0 on a public road
        self.public = self.start[self.lane == 0].max() + 1          # the junctions of the public map have the first numbers
        self.metres = edges["length"].to_numpy()
        self.crashes = edges["crash_risk"].to_numpy()
        self.signal = edges["ends_at_signal"].to_numpy()
        self.kind = edges["road_type"].to_numpy()
        # A service road beside a highway has the highway's air and noise, whatever its tag says.
        self.air_kind = np.where(edges["beside_major"], "major", self.kind)
        points = gpd.GeoSeries(gpd.points_from_xy(junctions["x"], junctions["y"]), crs=4326).to_crs(config.METRES)
        self.points = np.column_stack([points.x, points.y])
        self.finder = cKDTree(self.points[:self.public])

    def nearest(self, lat, lon):
        """-> (number of the nearest public junction, metres away)"""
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
        order = order[self.lane[order] == 0]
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


def random_trips(road_map, count=100, seed=42):
    """Pairs of random public junctions 3 to 12 km apart, away from the edge of the map."""
    rng = np.random.default_rng(seed)
    x, y = road_map.points[:road_map.public].T
    inner = np.flatnonzero((x > x.min() + 1000) & (x < x.max() - 1000) & (y > y.min() + 1000) & (y < y.max() - 1000))
    pairs = []
    while len(pairs) < count:
        a, b = rng.choice(inner, 2)
        if 3000 < np.hypot(x[a] - x[b], y[a] - y[b]) < 12000:
            pairs.append((int(a), int(b)))
    return pairs
