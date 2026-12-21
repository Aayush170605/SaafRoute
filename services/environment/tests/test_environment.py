"""Tests with no downloads and no Docker."""

import fakeredis
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import LineString

from prototype.tests.test_small import little_map
from services.environment import blackspots, costs, export_map, pack, store, worker

SPEEDS = {"quiet": {"major": 50, "arterial": 35, "residential": 25}, "usual": {"major": 21, "arterial": 15, "residential": 11},
          "jammed": {"major": 14, "arterial": 14, "residential": 14}}


def test_pack_gives_back_the_same_numbers():
    arrays = {"a": np.array([1, -2, 3], "i4"), "b": np.array([0.5, 1e9], "f4"), "c": np.array([255, 0], "u1"), "none": np.array([], "f4")}
    facts, back = pack.unpack(pack.MAP, pack.pack(pack.MAP, {"name": "ಹೆಬ್ಬಾಳ"}, arrays))
    assert facts == {"name": "ಹೆಬ್ಬಾಳ"}
    assert all((back[k] == v).all() and back[k].dtype == v.dtype for k, v in arrays.items())
    with pytest.raises(ValueError):
        pack.unpack(pack.COSTS, pack.pack(pack.MAP, {}, {}))
    with pytest.raises(ValueError):
        pack.pack(pack.MAP, {}, {"wrong": np.array([1.0], "f8")})


def test_roads_and_costs_use_the_same_order():
    road_map = little_map()
    data, order = export_map.make(road_map)
    facts, roads = pack.unpack(pack.MAP, data)
    _, cost = pack.unpack(pack.COSTS, costs.make(road_map, order, facts["map_id"], SPEEDS, {"pm25": 50, "time": "x"}, 1))
    speed = np.array([21, 15, 11])[roads["kind"]]
    assert cost["minutes_usual"] == pytest.approx(roads["metres"] / 1000 / speed * 60, rel=1e-5)
    assert (np.diff(roads["first_road"]) >= 1).all() and roads["first_road"][-1] == len(roads["to"])
    major = roads["kind"] == 0
    assert (cost["pm_a_usual"][major] / cost["minutes_usual"][major]).tolist() == pytest.approx([50 * 43 / 28] * major.sum(), rel=1e-5)


def test_bad_costs_are_refused():
    road_map = little_map()
    data, order = export_map.make(road_map)
    road_map.crashes = road_map.crashes.copy()
    road_map.crashes[0] = np.nan
    with pytest.raises(ValueError, match="crashes"):
        costs.make(road_map, order, "m", SPEEDS, {}, 1)


def test_every_hour_has_a_known_state():
    assert len(costs.WEEKDAY) == len(costs.WEEKEND) == 24
    assert set(costs.WEEKDAY + costs.WEEKEND) <= set(SPEEDS)
    assert (costs.WEEKDAY[9], costs.WEEKDAY[18], costs.WEEKDAY[13], costs.WEEKDAY[23]) == ("jammed", "jammed", "usual", "quiet")


def test_the_newest_reading_wins_even_across_time_zones():
    old, new = {"pm25": 40, "time": "2026-12-21T12:45:00+05:30"}, {"pm25": 60, "time": "2026-12-21T08:15:00+00:00"}
    assert worker.newer(old, new) is new and worker.newer(new, old) is new
    assert worker.newer(None, old) is old and worker.newer(None, None) is None


def test_redis_gets_the_costs_and_their_number_together():
    cache = fakeredis.FakeRedis()
    store.publish(cache, 7, b"costs")
    assert cache.get(store.REDIS_KEY) == b"costs" and int(cache.get(store.REDIS_KEY + ":version")) == 7


def test_black_spots_need_five_serious_recent_crashes_close_together():
    lat, lon = 13.05, 77.60
    edges = gpd.GeoDataFrame({"road_type": ["major"], "name": ["Test Road"], "length": [5000.0]},
                             geometry=[LineString([(lon, lat), (lon + 0.05, lat)])], crs=4326)
    def rows(at, count, year=2022, severity="Fatal"):
        return pd.DataFrame({"lat": lat, "lon": [at + i * 1e-4 for i in range(count)], "year": year, "severity": severity})
    mapped = pd.concat([rows(77.61, 6), rows(77.62, 4), rows(77.63, 9, year=2016), rows(77.64, 9, severity="Simple Injury")])
    spots = blackspots.find(edges, mapped)
    assert [(s["road_name"], s["crashes"], s["deaths"]) for s in spots] == [("Test Road", 6, 6)]
