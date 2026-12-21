"""Quick tests on tiny made-up inputs. They need no downloads."""
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString

from prototype import air, config, crashes, gps, roads
from prototype.routes import RoadMap

LAT, LON = 13.08, 77.60
STEP = 0.01                         # about 1.1 km


def little_map():
    """A square: A to C along a major road through B, or along residential roads through D."""
    spots = {"A": (0, 0), "B": (1, 0), "C": (1, 1), "D": (0, 1)}
    junctions = pd.DataFrame({"osmid": list(spots), "x": [LON + STEP * x for x, _ in spots.values()],
                              "y": [LAT + STEP * y for _, y in spots.values()]})
    where = junctions.set_index("osmid")
    rows = []
    for u, v, kind in (("A", "B", "major"), ("B", "C", "major"), ("A", "D", "residential"), ("D", "C", "residential")):
        for a, b in ((u, v), (v, u)):
            rows.append({"u": a, "v": b, "road_type": kind, "length": 1100.0, "ends_at_signal": False, "name": kind, "oneway": False,
                         "beside_major": False, "crash_risk": 1.0 if kind == "major" else 0.1,
                         "geometry": LineString([(where.x[a], where.y[a]), (where.x[b], where.y[b])])})
    # A second, longer road from A to B. The search must not pick it.
    rows.append({**rows[0], "length": 5000.0})
    return RoadMap(junctions, gpd.GeoDataFrame(rows, crs=4326))


def test_fastest_route_uses_the_fast_road_and_the_shorter_of_two_parallel_roads():
    road_map = little_map()
    costs = road_map.costs(config.START_SPEED)
    route = road_map.cheapest(0, 2, costs["minutes"])
    assert list(road_map.kind[route]) == ["major", "major"]
    assert road_map.totals(route, costs)["km"] == pytest.approx(2.2)


def test_a_different_cleaner_route_is_found_and_qualifies():
    road_map = little_map()
    found = road_map.options(0, 2, road_map.costs({"major": 20, "arterial": 18, "residential": 18}))
    result = [road_map.compare(found[0], r) for r in found[1:]]
    assert any(r["qualifies"] and "fumes" in r["better"] and "crashes" in r["better"] for r in result)


def test_a_route_that_takes_too_long_never_qualifies():
    road_map = little_map()
    found = road_map.options(0, 2, road_map.costs({"major": 60, "arterial": 30, "residential": 15}))
    assert not any(road_map.compare(found[0], r)["qualifies"] for r in found[1:])


def test_a_service_road_gets_the_highways_air():
    far, near = 0.01, 0.0002          # about 1.1 km and 22 m
    lines = [LineString([(LON, LAT + d), (LON + STEP, LAT + d)]) for d in (0, near, far)]
    edges = gpd.GeoDataFrame({"road_type": ["major", "arterial", "arterial"]}, geometry=lines, crs=4326)
    assert list(roads.beside_major(edges)) == [False, True, False]


def test_ramps_follow_their_parent_road_and_other_tags_are_dropped():
    assert roads.road_type("trunk_link") == "major"
    assert roads.road_type("bus_stop") is None


def crash_rows(texts, lat=13.05, lon=77.60):
    return pd.DataFrame({"road_text": texts, "lat": lat, "lon": lon})


def test_a_point_reused_for_many_roads_is_a_placeholder():
    assert crashes.placeholder(crash_rows(["mg road", "bb road", "nh 4", "mes road", "apmc yard"])).all()


def test_many_crashes_on_one_road_are_kept():
    assert not crashes.placeholder(crash_rows(["bb road"] * 6 + ["cbi road"])).any()


def test_a_station_that_maps_few_crashes_does_not_look_safer():
    """Two identical roads, one crash each on the map. One station maps all its crashes, one maps 10%."""
    lines = [LineString([(LON + d, LAT), (LON + d + 0.005, LAT)]) for d in (0, 0.05)]
    edges = gpd.GeoDataFrame({"road_type": ["arterial"] * 2, "length": [540.0] * 2}, geometry=lines, crs=4326)
    mapped = pd.DataFrame({"station": ["full", "tenth"], "lat": LAT, "lon": [LON + 0.0025, LON + 0.0525]})
    result, _ = crashes.risk(edges, mapped, pd.Series({"full": 1.0, "tenth": 0.1}))
    assert result[1] > result[0]


def test_air_readings_outside_the_rules_are_rejected():
    assert air.is_valid(55)
    assert not any(air.is_valid(v) for v in (None, 0, -3, 501))


def track(name, start, metres_per_second, seconds=400):
    time = pd.Timestamp(start, tz="UTC") + pd.to_timedelta(np.arange(seconds), unit="s")
    return pd.DataFrame({"track": name, "lat": LAT + np.arange(seconds) * metres_per_second / 111_195,
                         "lon": LON, "time": time})


def test_gps_drives_give_the_right_speed_and_skip_walks_and_repeats():
    points = pd.concat([track("car", "2026-01-05 03:30", 10), track("same car again", "2026-01-05 03:30", 10),
                        track("walk", "2026-01-05 05:00", 1.4, 1500)])
    table = gps.drives(points)
    assert len(table) == 1
    assert table["kmh"][0] == pytest.approx(36, rel=0.01)
    assert table["start"][0].hour == 9          # 03:30 UTC is 09:00 in India
