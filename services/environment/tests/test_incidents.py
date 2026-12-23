"""Problems on roads, from the first report until they end (CP-24). Needs PostgreSQL, and undoes all it does."""
import datetime as dt
import uuid

import numpy as np
import psycopg
import pytest
from fastapi.testclient import TestClient

from services.environment import api, costs, for_agents, incidents, pack
from services.shared import events

from .little_map import LAT, LON, STEP
from .test_api import RAVI, REVIEWER, full, web  # noqa: F401
from .test_database import db  # noqa: F401
from .test_news import listening, make_worker, redis, until, url  # noqa: F401

HERE = {"lat": LAT + 0.0001, "lon": LON + STEP / 2}
ASHA = {"X-User-ID": "asha"}
NOTICE = {"notice_id": str(uuid.uuid4()), "notice": "major is closed near Hebbal", "sent_by": "meera", "kind": "closed", "severity": "closed", "road": "major", **HERE}


def ahead(hours):
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=hours)).isoformat()


@pytest.fixture
def door(full):  # noqa: F811
    """The agent's door, with the same database as the ordinary API"""
    with TestClient(for_agents.app) as client:
        own, for_agents.app.state.db, for_agents.app.state.places = for_agents.app.state.db, api.app.state.db, api.app.state.places
        yield client
        for_agents.app.state.db = own


# --- The agent's door ---
def test_the_agent_can_look_but_never_approve(door):
    assert {r.path for r in for_agents.app.routes if "/openapi" not in r.path and "/docs" not in r.path and "/redoc" not in r.path} == {"/names", "/roads", "/problems", "/proposals", "/alive"}
    found = door.get("/roads", params={"q": "Major", "near": "Hebbal"}).json()
    assert found["place"] == "Hebbal" and found["roads"][0]["name"] == "major" and found["roads"][0]["metres_from_place"] > 1000
    assert door.post("/names", json={"text": "Accident at Hebbal"}).json() == {"mentioned": ["hebbal"]}


def test_a_proposed_closure_waits_for_a_reviewer(door, full):  # noqa: F811
    made = door.post("/proposals", json={**NOTICE, "ends": ahead(5)})
    assert made.status_code == 200 and made.json()["status"] == "waiting"
    assert door.post("/proposals", json={**NOTICE, "ends": ahead(5)}).json() == made.json()          # sent twice, stored once
    assert full.get("/incidents").json() == []
    [row] = full.get("/incidents/waiting").json()
    assert row["notice"] == NOTICE["notice"] and row["by_agent"] and row["line"]["type"] == "MultiLineString" and "reported_by" not in row
    changed = full.post(f"/incidents/{row['id']}/approve", headers=REVIEWER, json={"severity": "slow", "metres": 400, "hours": 1}).json()
    assert changed["severity"] == "slow" and changed["status"] == "approved"


@pytest.mark.parametrize("change, why", [
    ({"road": "All roads"}, "isn't on our map"), ({"ends": ahead(-1)}, "already over"), ({"starts": ahead(48)}, "Send it again"),
    ({"metres": 50_000}, "at most"), ({"lat": LAT + 5 * STEP}, "isn't on that road"),
])
def test_proposals_that_break_a_rule(door, change, why):
    refused = door.post("/proposals", json={**NOTICE, **change})
    assert refused.status_code == 409 and why in refused.json()["detail"]


def test_the_same_closure_from_another_notice_is_not_added_again(door):
    door.post("/proposals", json=NOTICE)
    assert "on the list" in door.post("/proposals", json={**NOTICE, "notice_id": str(uuid.uuid4())}).json()["detail"]


def test_a_reviewer_can_end_a_problem_early(door, full):  # noqa: F811
    for starts in (None, ahead(3)):                             # one in force, and one that has yet to begin
        made = door.post("/proposals", json={**NOTICE, "notice_id": str(uuid.uuid4()), "starts": starts, "ends": ahead(5)}).json()["id"]
        assert full.post(f"/incidents/{made}/end", headers=REVIEWER).status_code == 409                 # not approved yet
        full.post(f"/incidents/{made}/approve", headers=REVIEWER, json={})
        assert len(full.get("/incidents").json()) == 1
        assert full.post(f"/incidents/{made}/end", headers=REVIEWER).status_code == 200
        assert full.get("/incidents").json() == [] and full.post(f"/incidents/{made}/end", headers=REVIEWER).status_code == 409


# --- Who may change a road ---
def test_a_slow_road_needs_two_different_people(full):  # noqa: F811
    slow = {"kind": "slow", **HERE}
    for _ in range(2):
        assert full.post("/reports", headers=RAVI, json=slow).json()["status"] == "waiting"         # the same person twice is one person
    assert full.post("/reports", headers=ASHA, json={"kind": "slow", "lat": LAT + STEP / 2, "lon": LON + STEP + 0.0001}).json()["status"] == "waiting"    # 1 km away
    assert full.post("/reports", headers=ASHA, json=slow).json()["status"] == "approved"
    [live] = full.get("/incidents").json()
    assert live["severity"] == "slow" and dt.datetime.fromisoformat(live["ends_at"]) - dt.datetime.now(dt.timezone.utc) <= dt.timedelta(hours=1)


def test_a_notice_and_a_report_also_count_as_two_people(door, full):  # noqa: F811
    full.post("/reports", headers=RAVI, json={"kind": "crash", **HERE})
    slow = {**NOTICE, "kind": "slow", "severity": "slow"}
    assert door.get("/problems", params={"road": "major", **HERE}).json()[0]["kind"] == "crash"
    assert door.post("/proposals", json={**slow, "sent_by": "ravi"}).status_code == 409               # his own report again
    assert door.post("/proposals", json=slow).json()["status"] == "approved"


def test_any_number_of_people_can_not_close_a_road(full, db):  # noqa: F811
    for person in "abcdef":
        assert full.post("/reports", headers={"X-User-ID": person}, json={"kind": "closed", **HERE}).json()["status"] == "waiting"
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():                              # and the database says no as well
        incidents.settle(db, full.get("/incidents/waiting").json()[0]["id"], "approved", None, "two people", ends=incidents.now(db) + dt.timedelta(hours=1))


def test_an_approval_keeps_the_rules_too(full, db):  # noqa: F811
    made = full.post("/reports", headers=RAVI, json={"kind": "closed", **HERE}).json()
    db.execute("UPDATE incidents SET ends_at = now() - interval '1 minute'")
    late = full.post(f"/incidents/{made['id']}/approve", headers=REVIEWER, json={})
    assert late.status_code == 409 and "over" in late.json()["detail"]
    assert full.post(f"/incidents/{made['id']}/approve", headers=REVIEWER, json={"metres": 9000}).status_code == 422
    assert full.post(f"/incidents/{made['id']}/approve", headers=REVIEWER, json={"hours": 24}).json()["status"] == "approved"


# --- What it does to the costs ---
def test_an_approved_closure_changes_the_costs_until_it_ends(make_worker, url, redis, monkeypatch):  # noqa: F811
    """No Kafka here, and it still works: approving is a change in our own database."""
    monkeypatch.setattr(events, "GIVE_UP", 1)
    one = make_worker()

    def now_closed():
        return int(pack.unpack(pack.COSTS, redis.get("saafroute:costs"))[1]["closed"].sum()) if redis.exists("saafroute:costs") else None
    with listening(one, "127.0.0.1:1"):
        until(lambda: now_closed() == 0)
        with psycopg.connect(url, options="-c search_path=environment,public", row_factory=psycopg.rows.dict_row, autocommit=True) as link:
            with link.transaction():
                at = incidents.put_on_road(link, HERE)
                found = {"kind": "closed", "severity": "closed", "road_name": "major", "lat": at["lat"], "lon": at["lon"], "metres": 150, "starts": incidents.now(link)}
                row = incidents.add(link, found, "ravi")
                incidents.approve(link, row["id"], "meera", hours=2)
            until(lambda: now_closed() == 3)                        # A to B, back, and the longer way from A to B. Not the next stretch of the same road
            link.execute("UPDATE environment.incidents SET ends_at = now()")
            until(lambda: now_closed() == 0)


def test_a_slow_road_costs_twice_as_much(make_worker):  # noqa: F811
    one = make_worker()
    before = pack.unpack(pack.COSTS, costs.make(one.road_map, one.order, one.map_id, one.speeds, {}, 1))[1]
    after = pack.unpack(pack.COSTS, costs.make(one.road_map, one.order, one.map_id, one.speeds, {}, 2, [("x", "slow", [2, 3]), ("y", "slow", [3])]))[1]
    for name in ("minutes_usual", "pm_a_jammed", "noisy_quiet"):
        assert np.allclose(np.delete(after[name], [2, 3]), np.delete(before[name], [2, 3])) and np.allclose(after[name][[2, 3]], 2 * before[name][[2, 3]])
    assert np.array_equal(after["crashes"], before["crashes"]) and after["closed"].sum() == 0
