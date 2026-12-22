"""Quick tests on tiny made-up inputs. They need no downloads."""
import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import LineString

from services.environment import air, config, crashes, roads

from .little_map import LAT, LON, STEP, little_map


def test_fastest_route_uses_the_fast_road_and_the_shorter_of_two_parallel_roads():
    road_map = little_map()
    costs = road_map.costs(config.START_SPEED)
    route = road_map.cheapest(0, 2, costs["minutes"])
    assert list(road_map.kind[route]) == ["major", "major"]
    assert road_map.totals(route, costs)["km"] == pytest.approx(2.2)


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
