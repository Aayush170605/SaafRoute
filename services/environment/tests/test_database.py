"""Tests against a real PostgreSQL with PostGIS. Skipped when it isn't running.

Everything happens in one transaction that is undone at the end, so real data is never changed.
"""
import os

import psycopg
import pytest

from prototype.tests.test_small import little_map
from services.environment import costs, export_map, pack, store
from services.environment.tests.test_environment import SPEEDS

URL = os.environ.get("TEST_DATABASE_URL", "postgresql://environment:local-only@127.0.0.1:5433/saafroute")


@pytest.fixture
def db():
    try:
        link = store.connect(URL)
    except psycopg.OperationalError:
        if "TEST_DATABASE_URL" in os.environ:       # CI must never skip this by accident
            raise
        pytest.skip("PostgreSQL isn't running")
    try:
        store.create_tables(link)
        link.execute("DELETE FROM air_readings")
        yield link
    finally:
        link.rollback()
        link.close()


def test_roads_are_saved_once_and_can_be_searched_by_place(db):
    road_map = little_map()
    data, order = export_map.make(road_map)
    map_id = pack.unpack(pack.MAP, data)[0]["map_id"]
    spot = {"road_name": "major", "crashes": 6, "deaths": 2, "first_year": 2021, "last_year": 2023, "lat": 13.08, "lon": 77.605}
    args = (map_id, road_map.edges.iloc[order], road_map.crashes[order], [True] * len(order), [spot])
    assert store.save_roads(db, *args) and not store.save_roads(db, *args)
    assert db.execute("SELECT count(*) FROM roads").fetchone()[0] == len(order)
    nearest = db.execute("""SELECT r.kind FROM blackspots b CROSS JOIN LATERAL
                            (SELECT kind FROM roads ORDER BY line <-> b.place LIMIT 1) r""").fetchone()
    assert nearest[0] == "major"
    assert db.execute("SELECT count(*) FROM noise_levels").fetchone()[0] == 3


def test_the_newest_reading_is_returned_and_repeats_are_ignored(db):
    assert store.newest_reading(db, 1) is None
    for time, value in (("2026-12-21T12:45:00+05:30", 45), ("2026-12-21T08:15:00+00:00", 50), ("2026-12-21T12:45:00+05:30", 99)):
        store.save_reading(db, 1, {"time": time, "pm25": value})
    assert store.newest_reading(db, 1)["pm25"] == 50
    assert db.execute("SELECT count(*), max(pm25) FROM air_readings").fetchone() == (2, 50)


@pytest.mark.parametrize("value", [0, -1, 501])
def test_the_database_also_refuses_bad_readings(db, value):
    with pytest.raises(psycopg.errors.CheckViolation):
        store.save_reading(db, 1, {"time": "2026-12-21T12:45:00+05:30", "pm25": value})


def test_each_cost_version_says_where_its_numbers_came_from(db):
    road_map = little_map()
    data, order = export_map.make(road_map)
    map_id = pack.unpack(pack.MAP, data)[0]["map_id"]
    facts, _ = pack.unpack(pack.COSTS, costs.make(road_map, order, map_id, SPEEDS, {}, 1))
    store.save_version(db, facts)
    sources, measured = db.execute("SELECT sources, pm25_measured_at FROM cost_versions WHERE version = 1").fetchone()
    assert {"minutes", "pm_a", "crashes", "noisy"} <= set(sources) and measured is None
