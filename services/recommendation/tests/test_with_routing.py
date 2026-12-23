"""The Python API talking to the real Go service on the real map. Skipped until ./start.sh has built the data."""
import os
import shutil
import socket
import subprocess
import time

import pytest

from prototype import trips
from services.environment import build, config
from services.environment.roadmap import random_trips
from services.recommendation import tags

GO = shutil.which("go") or "/opt/homebrew/bin/go"
READY = (config.RAW / "costs.bin").exists() and (config.RAW / "roadmap.bin").exists() and os.path.exists(GO)
pytestmark = pytest.mark.skipif(not READY, reason="run ./start.sh once first")


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    from fastapi.testclient import TestClient
    program = tmp_path_factory.mktemp("bin") / "routing"
    subprocess.run([GO, "build", "-o", program, "./services/routing"], cwd=config.ROOT, check=True)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{s.getsockname()[1]}"
    os.environ["ROUTING_ADDR"] = address
    settings = {"ROUTING_ADDR": address, "MAP_FILE": str(config.RAW / "roadmap.bin"), "COSTS_FILE": str(config.RAW / "costs.bin"), "PATH": os.environ["PATH"]}
    running = subprocess.Popen([program], cwd=config.ROOT, env=settings, stderr=subprocess.DEVNULL)
    from services.recommendation.app import app
    try:
        with TestClient(app) as client:
            for _ in range(100):
                if client.get("/ready").status_code == 200:
                    break
                time.sleep(0.1)
            yield client
    finally:
        running.terminate()
        assert running.wait(15) == 0            # it must also stop cleanly


def place(p):
    return {"lat": p[0], "lon": p[1]}


def test_go_gives_the_same_fastest_routes_as_phase_1(web):
    """Two separate programs, in two languages, on the same 60 trips."""
    road_map, speeds, _ = build.load()
    for traffic in ("quiet", "usual", "jammed"):
        costs = road_map.costs(speeds[traffic])
        for a, b in random_trips(road_map, count=20, seed=8):
            ours = road_map.totals(road_map.cheapest(a, b, costs["minutes"]), costs)
            ends = [road_map.edges.geometry.iloc[int((road_map.start == j).argmax())].coords[0] for j in (a, b)]
            reply = web.post("/routes", json={"start": place(ends[0][::-1]), "end": place(ends[1][::-1]), "traffic": traffic})
            [fastest] = [r for r in reply.json()["routes"] if "fastest" in r["tags"]]
            assert fastest["minutes"] == pytest.approx(ours["minutes"], abs=0.06)
            assert fastest["km"] == pytest.approx(ours["km"], abs=0.06)


@pytest.mark.parametrize("wish", tags.TAGS)
def test_a_normal_trip(web, wish):
    trip = {"start": place(trips.PLACES["Yelahanka"]), "end": place(trips.PLACES["Manyata Tech Park"]), "traffic": "usual"}
    ranking = [wish, *(t for t in tags.TAGS if t != wish)]
    answer = web.post("/routes", json={**trip, "priorities": {"ranking": ranking, "limit": 0.3}}).json()
    routes = answer["routes"]
    assert 2 <= len(routes) <= 4 and routes[0]["tags"][0] == wish and wish in answer["summary"] + routes[0]["label"].lower()
    assert sorted(t for r in routes for t in r["tags"]) == sorted(tags.TAGS)            # every tag once
    assert answer["data"]["costs_version"] > 0 and isinstance(answer["data"]["old"], bool)
    for r in routes:
        assert len(r["stops"]) <= (0 if "fastest" in r["tags"] else 3) and ("reason" in r) == ("fastest" not in r["tags"])
        assert "change" not in r or (r["change"]["time"] <= 0.3 and r["reason"].endswith("."))


@pytest.mark.parametrize("body, status, words", [
    ({"start": {"lat": 12.97, "lon": 77.59}, "end": {"lat": 13.05, "lon": 77.6}}, 400, "outside the map area"),
    ({"start": {"lat": 13.05, "lon": 77.6}, "end": {"lat": 13.05, "lon": 77.6}}, 400, "same junction"),
    ({"start": {"lat": 500, "lon": 77.6}, "end": {"lat": 13.05, "lon": 77.6}}, 422, "lat"),
    ({"start": {"lat": 13.1, "lon": 77.6}, "end": {"lat": 13.05, "lon": 77.6}, "departure": "2026-12-21T09:00:00"}, 422, "timezone"),
    ({}, 422, "start"),
])
def test_bad_requests(web, body, status, words):
    reply = web.post("/routes", json=body)
    assert reply.status_code == status and words in reply.text
