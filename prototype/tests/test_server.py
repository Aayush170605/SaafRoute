"""Tests of the page's API, over real HTTP. Skipped until the map has been built."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import numpy as np
import pytest
from shapely.geometry import Point

from prototype import build, config, server, trips

pytestmark = pytest.mark.skipif(not build.FACTS.exists(), reason="run ./start.sh once first")


@pytest.fixture(scope="module")
def ask():
    web = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(server.App()))
    threading.Thread(target=web.serve_forever, daemon=True).start()

    def get(path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{web.server_port}{path}") as reply:
                return reply.status, reply.read()
        except urllib.error.HTTPError as problem:
            return problem.code, problem.read()
    yield get
    web.shutdown()


def route_url(a, b, traffic="usual"):
    return f"/api/routes?from={a[0]},{a[1]}&to={b[0]},{b[1]}&traffic={traffic}"


@pytest.mark.parametrize("traffic", ["quiet", "usual", "jammed"])
def test_routes_start_and_end_where_asked(ask, traffic):
    a, b = trips.PLACES["Yelahanka"], trips.PLACES["Manyata Tech Park"]
    status, body = ask(route_url(a, b, traffic))
    answer = json.loads(body)
    assert status == 200 and 2 <= len(answer["routes"]) <= server.MAX_ROUTES
    fastest = answer["routes"][0]
    assert len({r["label"] for r in answer["routes"]}) == len(answer["routes"])
    for route in answer["routes"]:
        for point, wanted in ((route["line"][0], a), (route["line"][-1], b)):
            assert trips.metres_apart((point[1], point[0]), wanted) < 300
        steps = [trips.metres_apart((p[1], p[0]), (q[1], q[0])) for p, q in zip(route["line"], route["line"][1:])]
        assert sum(steps) / 1000 == pytest.approx(route["km"], abs=0.1)      # the drawn line has no gaps
        assert route["minutes"] <= fastest["minutes"] * (1 + config.MAX_EXTRA_TIME) + 0.1
        assert route["google"].count("%7C") <= 2                             # at most three stops


@pytest.mark.parametrize("path, words", [
    (route_url((12.97, 77.59), trips.PLACES["Hebbal"]), "inside the map area"),
    (route_url(trips.PLACES["Hebbal"], trips.PLACES["Hebbal"], "flying"), "traffic must be"),
    ("/api/routes?from=13.04,77.59", "Missing"),
    ("/api/routes?from=abc&to=13.05,77.6", "error"),
])
def test_bad_requests_get_a_clear_message(ask, path, words):
    status, body = ask(path)
    assert status == 400 and words in body.decode()


def test_same_start_and_end(ask):
    status, body = ask(route_url(trips.PLACES["Hebbal"], trips.PLACES["Hebbal"]))
    assert status == 200 and "same junction" in body.decode()


def test_page_and_place_list_load(ask):
    assert b"SaafRoute" in ask("/")[1]
    names = {p["name"] for p in json.loads(ask("/api/places")[1])}
    assert {"Hebbal", "Yelahanka", "Jakkur"} <= names
    assert ask("/../.env")[0] == 404


def test_the_reason_uses_only_the_numbers_given():
    change = {"fumes": -0.314, "crashes": -0.449, "noise": -0.2, "pm25": 0.06, "better": ["fumes", "crashes", "noise"]}
    assert server.sentence(change, 2.4) == (
        "2 min longer than the fastest, with about 31% less exhaust fumes, 45% fewer recorded crashes "
        "and 20% less time on noisy roads. But 6% more PM2.5.")


def change(extra_time, qualifies=True, **changes):
    values = {"fumes": 0, "crashes": 0, "noise": 0, "pm25": 0, **changes}
    return {**values, "extra_time": extra_time, "qualifies": qualifies,
            "better": [f for f, v in values.items() if v <= -config.CLEAR_GAIN]}


def test_a_route_that_loses_on_more_than_it_wins_is_not_suggested():
    assert server.suggest([change(0.2, crashes=-0.69, noise=0.22, pm25=0.15)]) == 0
    assert server.suggest([change(0.2, crashes=-0.69, noise=0.22, pm25=0.15), change(0.1, fumes=-0.2)]) == 2
    assert server.suggest([change(0.1, fumes=-0.2, qualifies=False)]) == 0
    assert server.suggest([]) == 0


def test_google_stops_are_in_order_on_ordinary_two_way_roads():
    app = server.App()
    seen = 0
    for a, b in trips.random_trips(app.map, count=15, seed=3):
        for route in app.map.options(a, b, app.costs["usual"]):
            along = -1
            for x, y in app.stops(route):
                gaps = [app.map.lines[i].distance(Point(x, y)) for i in route.edges]
                place = int(np.argmin(gaps))
                road = app.map.edges.iloc[route.edges[place]]
                assert gaps[place] < 1e-9 and place > along
                assert not road["oneway"] and not road["beside_major"] and road["road_type"] != "major"
                along, seen = place, seen + 1
    assert seen > 50
