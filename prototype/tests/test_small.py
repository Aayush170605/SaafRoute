"""Quick tests on tiny made-up inputs. They need no downloads."""
import numpy as np
import pandas as pd
import pytest

from prototype import gps
from prototype.routes import compare, options
from services.environment.tests.little_map import LAT, LON, little_map


def test_a_different_cleaner_route_is_found_and_qualifies():
    road_map = little_map()
    found = options(road_map, 0, 2, road_map.costs({"major": 20, "arterial": 18, "residential": 18}))
    result = [compare(road_map, found[0], r) for r in found[1:]]
    assert any(r["qualifies"] and "fumes" in r["better"] and "crashes" in r["better"] for r in result)


def test_a_route_that_takes_too_long_never_qualifies():
    road_map = little_map()
    found = options(road_map, 0, 2, road_map.costs({"major": 60, "arterial": 30, "residential": 15}))
    assert not any(compare(road_map, found[0], r)["qualifies"] for r in found[1:])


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
