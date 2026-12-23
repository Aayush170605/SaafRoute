"""A made-up map with four junctions, so tests need no downloads."""
import geopandas as gpd
import pandas as pd
from shapely.geometry import LineString

from services.environment.roadmap import RoadMap

LAT, LON = 13.08, 77.60
STEP = 0.01                         # about 1.1 km


def little_map():
    return RoadMap(*little_roads())


def little_roads():
    """A square: A to C along a major road through B, or along residential roads through D."""
    spots = {"A": (0, 0), "B": (1, 0), "C": (1, 1), "D": (0, 1)}
    junctions = pd.DataFrame({"osmid": list(spots), "x": [LON + STEP * x for x, _ in spots.values()],
                              "y": [LAT + STEP * y for _, y in spots.values()]})
    where = junctions.set_index("osmid")
    rows = []
    for u, v, kind in (("A", "B", "major"), ("B", "C", "major"), ("A", "D", "residential"), ("D", "C", "residential")):
        for a, b in ((u, v), (v, u)):
            rows.append({"u": a, "v": b, "road_type": kind, "highway": "primary" if kind == "major" else kind, "length": 1100.0, "ends_at_signal": False, "name": kind, "oneway": False,
                         "beside_major": False, "crash_risk": 1.0 if kind == "major" else 0.1,
                         "geometry": LineString([(where.x[a], where.y[a]), (where.x[b], where.y[b])])})
    # A second, longer road from A to B. The search must not pick it.
    rows.append({**rows[0], "length": 5000.0})
    return junctions, gpd.GeoDataFrame(rows, crs=4326)
