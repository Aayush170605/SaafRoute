"""Finds different routes for one trip and compares them. Only the Phase 1 go or no-go test uses this.

The Go service has its own, faster version in services/routing/routes.
"""
from dataclasses import dataclass

import geopandas as gpd
import numpy as np

from services.environment import config

# --- When is a second route worth choosing? (D6) ---
MAX_EXTRA_TIME = 0.30
MAX_SHARED = 0.70
MAX_BESIDE = 0.70
CLEAR_GAIN = 0.05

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


def shared(road_map, first, second):
    """Share of the second route's length that uses the first route's roads."""
    return float(road_map.metres[np.intersect1d(first, second)].sum() / road_map.metres[second].sum())


def beside(road_map, first, second):
    """Share of the second route that lies within 50 m of the first."""
    near = gpd.GeoSeries(road_map.lines_metres[first]).union_all().buffer(config.BESIDE_METRES)
    line = gpd.GeoSeries(road_map.lines_metres[second]).union_all()
    return float(line.intersection(near).length / line.length)


def options(road_map, start, end, costs):
    """The fastest route first, then the routes that lean towards air, safety, quiet and balance."""
    quickest = road_map.cheapest(start, end, costs["minutes"])
    if quickest is None or len(quickest) == 0:
        return []
    base = road_map.totals(quickest, costs)
    found = [Route("Fastest", quickest, base)]
    for strength in STRENGTHS:
        for label, lean in LEANS.items():
            used = {f: w * strength for f, w in lean.items() if base[f] > 0}
            # Divide by the fastest route's total, so minutes and crashes can be added (plan, 3.5).
            cost = (1 - sum(used.values())) * costs["minutes"] / base["minutes"]
            for factor, weight in used.items():
                cost = cost + weight * costs[factor] / base[factor]
            path = road_map.cheapest(start, end, cost)
            if not any(np.array_equal(path, r.edges) for r in found):
                found.append(Route(label, path, road_map.totals(path, costs)))
    return found


def compare(road_map, first, second):
    """How the second route differs, as changes from the first (-0.10 means 10% less)."""
    change = {f: (second.totals[f] / first.totals[f] - 1) if first.totals[f] > 0 else 0.0 for f in FACTORS}
    result = {
        "extra_time": second.totals["minutes"] / first.totals["minutes"] - 1,
        "shared": shared(road_map, first.edges, second.edges),
        # Two factors each for PM2.5 and fumes. Take the worse one, so both must agree (plan, 3.6).
        "pm25": max(change["pm_a"], change["pm_b"]),
        "fumes": max(change["soot"], change["ultrafine"]),
        "crashes": change["crashes"],
        "noise": change["noisy_minutes"],
    }
    result["better"] = [f for f in ("pm25", "fumes", "crashes", "noise") if result[f] <= -CLEAR_GAIN]
    # Measuring distance is slower, so only do it when the route could count as different.
    maybe = result["extra_time"] < MAX_EXTRA_TIME and result["shared"] < MAX_SHARED
    result["beside"] = beside(road_map, first.edges, second.edges) if maybe else None
    result["different"] = maybe and result["beside"] < MAX_BESIDE
    result["qualifies"] = result["different"] and bool(result["better"])
    return result
