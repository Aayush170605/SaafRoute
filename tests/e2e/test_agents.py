"""The story of Phase 5, through the front door: a notice is read by a real language model, a reviewer approves it, routes keep
away from the closed road, and when it is over they come back. Uses 2 of the 100 free questions a day. Run ./start.sh first, then:

    .venv/bin/python -m pytest -q tests/e2e/test_agents.py
"""
import time

import pytest

from .test_signed_in import call, people, running  # noqa: F401

pytestmark = pytest.mark.skipif(not running(), reason="start ./start.sh with Docker first")
KOGILU, HEBBAL = {"lat": 13.1035, "lon": 77.6140}, {"lat": 13.0382, "lon": 77.5919}
NOTICE = "Thanisandra Main Road is closed for all vehicles near Bharatiya City for pipeline work, for the next 2 hours."


def until(what, seconds=60):
    ends = time.monotonic() + seconds
    while time.monotonic() < ends:
        got = what()
        if got:
            return got
        time.sleep(1)
    raise AssertionError("waited too long")


def spots(route):
    return {(round(lon, 5), round(lat, 5)) for lon, lat in route["line"]}


def test_a_closure_notice_changes_routes_until_it_is_over(call):  # noqa: F811
    assert call("ravi", "POST", "/notices", {"text": NOTICE}).status_code == 403               # only reviewers
    sent = call("reviewer", "POST", "/notices", {"text": NOTICE})
    assert sent.status_code == 202, sent.text

    def read():
        [mine] = [n for n in call("reviewer", "GET", "/notices").json() if n["id"] == sent.json()["id"]]
        return mine if mine["status"] not in ("new", "working") else None
    notice = until(read)
    assert notice["status"] == "proposed", notice
    [found] = [p for p in call("reviewer", "GET", "/incidents/waiting").json() if p["notice"] == NOTICE]
    assert found["road_name"] == "Thanisandra Main Road" and found["severity"] == "closed" and found["by_agent"]
    assert found["id"] not in [p["id"] for p in call(None, "GET", "/incidents").json()]            # nothing happens before a person says yes

    # A trip along the closed part: 700 m before it to 700 m after it, on the same road
    closed = {(round(x, 5), round(y, 5)) for part in found["line"]["coordinates"] for x, y in part}
    middle = {"lat": found["lat"], "lon": found["lon"]}
    trip = {"start": {**middle, "lat": middle["lat"] + 0.008}, "end": {**middle, "lat": middle["lat"] - 0.008}, "traffic": "usual"}

    def on_it():
        answer = call(None, "POST", "/routes", trip)
        return answer.ok and [len(spots(r) & closed) for r in answer.json()["routes"]]
    assert on_it()[0] >= 3                                      # the fastest route uses this road now
    try:
        assert call("reviewer", "POST", f"/incidents/{found['id']}/approve", {}).status_code == 200
        until(lambda: max(on_it() or [99]) <= 2, 20)            # none does. Touching it at a crossing is fine
    finally:
        assert call("reviewer", "POST", f"/incidents/{found['id']}/end").status_code == 200
    until(lambda: (on_it() or [0])[0] >= 3, 20)


def test_the_trip_assistant_understands_a_sentence(call):  # noqa: F811
    got = call("ravi", "POST", "/assistant", {"text": "Jakkur to Hebbal, cleanest air, at most 10 percent longer"})
    if got.status_code == 503 and "busy" in got.text:
        pytest.skip("the free daily questions to the language model are used up")
    assert got.status_code == 200, got.text
    said = got.json()
    assert said["trip"]["start"]["name"] == "Jakkur" and said["save"]["ranking"][0] == "cleanest" and said["save"]["limit"] == 0.1
    assert said["reply"].startswith(said["trip"]["answer"]["routes"][0]["label"])
