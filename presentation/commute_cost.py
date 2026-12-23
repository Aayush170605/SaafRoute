"""How much of a commute is on noisy roads? The numbers for the "cost" and "before and after" slides.

    ./start.sh once, so the map and bin/routing exist, then:  .venv/bin/python presentation/commute_cost.py

It asks our own routing service (a copy on a free port, stopped at the end) for the same 400 random trips as notebook 03, and
for the example trip of the deck. Noisy means roads that we estimate at 70 dB(A) or more. Everything here is an estimate.
"""
import os
import socket
import subprocess
import sys
from pathlib import Path

import grpc
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.environment import build  # noqa: E402
from services.environment.roadmap import random_trips  # noqa: E402
from services.recommendation import app as service  # noqa: E402

WORKDAYS = 5 * 48           # our assumption: 5 days a week, 48 weeks a year, there and back
YELAHANKA, MANYATA = (13.1007, 77.5963), (13.0484, 77.6207)


def main():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{s.getsockname()[1]}"
    program = os.environ.get("ROUTING", str(ROOT / "bin/routing"))
    running = subprocess.Popen([program], cwd=ROOT, env={"ROUTING_ADDR": address}, stderr=subprocess.DEVNULL)
    try:
        with grpc.insecure_channel(address) as channel:
            grpc.channel_ready_future(channel).result(timeout=20)
            ask = service.routing_pb2_grpc.RoutingStub(channel).FindRoutes

            def find(a, b, traffic):
                return ask(service.routing_pb2.FindRoutesRequest(start={"lat": a[0], "lon": a[1]}, end={"lat": b[0], "lon": b[1]},
                                                                 limit=0.2, traffic=traffic), timeout=10).routes

            road_map, _, _ = build.load()
            starts = [road_map.edges.geometry.iloc[int((road_map.start == j).argmax())].coords[0] for pair in random_trips(road_map, 400) for j in pair]
            spots = [(lat, lon) for lon, lat in starts]
            for traffic in ("usual", "jammed"):
                pairs = [(r[0], next(x for x in r if "quietest" in x.tags)) for r in (find(a, b, traffic) for a, b in zip(spots[::2], spots[1::2]))]
                fast, noisy, quiet = (float(np.median(v)) for v in zip(*((f.totals.minutes, f.totals.noisy_minutes, q.totals.noisy_minutes) for f, q in pairs)))
                print(f"400 trips, {traffic}: fastest {fast:.1f} min, {noisy:.1f} of them noisy. On the quietest route {quiet:.1f} noisy.",
                      f"A year: {noisy * 2 * WORKDAYS / 60:.0f} and {quiet * 2 * WORKDAYS / 60:.0f} hours")
            for traffic in ("usual", "jammed"):
                for r in find(YELAHANKA, MANYATA, traffic):
                    print(f"Yelahanka to Manyata, {traffic}: {'+'.join(r.tags)}, {r.metres / 1000:.1f} km, {r.totals.minutes:.1f} min, {r.totals.noisy_minutes:.1f} noisy,",
                          f"noise {r.change.noise:+.0%}, fumes {r.change.fumes:+.0%}, PM2.5 {r.change.pm25:+.0%}, via {' and '.join(r.via)}")
    finally:
        running.terminate()
        running.wait()


if __name__ == "__main__":
    main()
