"""The environment service's web API. The first tests need nothing. The rest need PostgreSQL and undo all they do."""
import contextlib
import datetime as dt
import uuid

import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from services.environment import api, costs, export_map, pack, places, store, usual_air

from .little_map import LAT, LON, STEP, little_map
from .test_database import db  # noqa: F401  (pytest finds it by name)

PLACES = [{"name": "Old Hebbal Road", "kind": "bus stop", "lat": 13.04, "lon": 77.6}, {"name": "Hebbal", "kind": "area", "lat": 13.038, "lon": 77.592, "kannada": "ಹೆಬ್ಬಾಳ"},
          {"name": "100% Mall_1", "kind": "mall", "lat": LAT, "lon": LON}]
ON_ROAD = {"kind": "closed", "lat": LAT + 0.0001, "lon": LON + STEP / 2, "note": "tree down, call 98450"}
RAVI, REVIEWER = {"X-User-ID": "ravi"}, {"X-User-ID": "meera"}


@pytest.fixture
def web(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(api.app) as client:
        api.app.state.places = PLACES
        yield client


@pytest.fixture
def full(web, db):  # noqa: F811
    """The same API with a real database. Every change is rolled back by the db fixture."""
    db.row_factory = dict_row
    road_map = little_map()
    data, order = export_map.make(road_map)
    db.execute("DELETE FROM incidents")
    store.save_places(db, PLACES)
    store.save_roads(db, pack.unpack(pack.MAP, data)[0]["map_id"], road_map.edges.iloc[order], road_map.crashes[order], [True] * len(order), [])

    class Rollback:
        pool = True

        @contextlib.contextmanager
        def __call__(self):
            with db.transaction():
                yield db
    real, api.app.state.db = api.app.state.db, Rollback()
    yield web
    api.app.state.db = real


def test_place_search_without_a_database(web):
    assert [p["name"] for p in web.get("/places?q=hebbal").json()] == ["Hebbal", "Old Hebbal Road"]
    assert web.get("/incidents").status_code == 503


def test_without_any_text_there_are_places_that_people_know(web):
    assert [p["name"] for p in web.get("/places").json()] == ["Hebbal"] == [p["name"] for p in web.get("/places?q=%20").json()]
    assert set(web.get("/places").json()[0]) == {"name", "kind", "lat", "lon"}


@pytest.mark.skipif(not places.FILE.exists(), reason="run ./start.sh once first")
def test_the_well_known_places_are_really_on_the_map():
    assert [p["name"] for p in places.well_known(places.load())] == list(places.WELL_KNOWN)


def test_place_search_in_the_database_gives_the_same_answer(full):
    assert [p["name"] for p in full.get("/places?q=hebbal").json()] == ["Hebbal", "Old Hebbal Road"]
    for text in ("%", "_"):                             # must be ordinary letters, not "match anything"
        assert [p["name"] for p in full.get("/places", params={"q": text}).json()] == ["100% Mall_1"]
    assert full.get("/places", params={"q": "'; DROP TABLE places; --"}).json() == []
    assert full.get("/places/near", params={"lat": LAT, "lon": LON + 0.001}).json()["name"] == "100% Mall_1"
    assert full.get("/places/near", params={"lat": 13.12, "lon": 77.56}).status_code == 404


@pytest.mark.parametrize("text, found", [("Hebal", ["Hebbal"]), ("ಹೆಬ್ಬಾಳ", ["Hebbal"]), ("ಹೆಬ್", ["Hebbal"]), ("ಮೈಸೂರು", []), ("Mysuru", []), ("xyz", [])])
def test_a_place_is_found_with_another_spelling_or_in_kannada(full, text, found):
    assert [p["name"] for p in full.get("/places", params={"q": text}).json()] == found


def test_a_report_is_private_until_approved_and_then_ends(full, db):  # noqa: F811
    made = full.post("/reports", headers=RAVI, json=ON_ROAD)
    assert made.status_code == 201 and made.json()["road_name"] == "major" and made.json()["status"] == "waiting"
    assert full.get("/incidents").json() == []
    assert full.get("/incidents/waiting").json()[0]["note"] == ON_ROAD["note"]

    done = full.post(f"/incidents/{made.json()['id']}/approve", headers=REVIEWER, json={"hours": 2})
    assert done.json()["status"] == "approved"
    public = full.get("/incidents").json()
    assert set(public[0]) == {"id", "kind", "severity", "road_name", "lat", "lon", "line", "starts_at", "ends_at"}       # no note, no reporter
    assert full.post(f"/incidents/{made.json()['id']}/reject", headers=REVIEWER).status_code == 409

    db.execute("UPDATE incidents SET decided_at = now() - interval '3 hours', ends_at = now() - interval '1 second'")
    assert full.get("/incidents").json() == []

    # The other services are told about both steps, but never what the note says or who wrote it (CP-18).
    news = db.execute("SELECT topic, data FROM outbox WHERE data->>'id' = %s ORDER BY id", (made.json()["id"],)).fetchall()
    assert [n["topic"] for n in news] == ["incidents.reported", "incidents.approved"]
    assert set(news[0]["data"]) == {"id", "kind", "road_name", "lat", "lon"} and set(news[1]["data"]) == {*news[0]["data"], "severity", "ends_at"}


def test_a_rejected_report_is_never_shown(full, db):  # noqa: F811
    made = full.post("/reports", headers=RAVI, json=ON_ROAD).json()
    assert full.post(f"/incidents/{made['id']}/reject", headers=REVIEWER).json()["status"] == "rejected"
    assert full.get("/incidents").json() == [] == full.get("/incidents/waiting").json()
    assert db.execute("SELECT count(*) AS n FROM outbox WHERE topic = 'incidents.approved' AND data->>'id' = %s", (made["id"],)).fetchone()["n"] == 0
    assert full.post(f"/incidents/{uuid.uuid4()}/approve", headers=REVIEWER, json={}).status_code == 404


@pytest.mark.parametrize("change, status", [({"lat": 13.12, "lon": 77.56}, 400), ({"lat": 12.9}, 422), ({"kind": "party"}, 422), ({"note": "x" * 201}, 422)])
def test_bad_reports(full, change, status):
    assert full.post("/reports", headers=RAVI, json={**ON_ROAD, **change}).status_code == status


def test_an_approval_lasts_a_day_at_most(full):
    made = full.post("/reports", headers=RAVI, json=ON_ROAD).json()
    for hours in (0, 25):
        assert full.post(f"/incidents/{made['id']}/approve", headers=REVIEWER, json={"hours": hours}).status_code == 422


@pytest.mark.parametrize("hour", range(0, 24, 3))
def test_the_best_time_is_soon_in_waking_hours_and_really_better(hour):
    now = dt.datetime(2026, 12, 21, hour, 20, tzinfo=costs.INDIA)
    answer = usual_air.best_time(now)
    best = answer["hours"][answer["best"]]
    assert len(answer["hours"]) == 13 and answer["hours"][0]["breathed"] == 0
    if answer["best"]:
        at = dt.datetime.fromisoformat(best["time"])
        assert best["breathed"] <= -usual_air.WORTH_IT and at.hour in usual_air.AWAKE
        assert dt.timedelta(0) < at - now <= dt.timedelta(hours=12)


def test_the_usual_air_table_is_complete():
    table = usual_air.json.loads(usual_air.FILE.read_text())["pm25_by_month_and_hour"]
    assert len(table) == 12 and all(len(hours) == 24 and all(0 < v <= 500 for v in hours) for hours in table.values())
