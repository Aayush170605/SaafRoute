"""Several copies of routing, and some of them stop (CP-21). Real gRPC connections, pretend answers."""
import asyncio
import contextlib
import os
import socket
import subprocess
import sys
from concurrent import futures
from pathlib import Path

import grpc

from services.recommendation import app as service

ROOT = Path(__file__).resolve().parents[3]
pb, pb_grpc = service.routing_pb2, service.routing_pb2_grpc


class Copy(pb_grpc.RoutingServicer):
    def __init__(self):
        self.asked, self.port, self.server = 0, free_port(), None

    def FindRoutes(self, request, context):
        self.asked += 1
        return pb.FindRoutesReply(traffic="usual")

    def start(self):
        self.server = grpc.server(futures.ThreadPoolExecutor(4))
        pb_grpc.add_RoutingServicer_to_server(self, self.server)
        assert self.server.add_insecure_port(f"127.0.0.1:{self.port}")
        self.server.start()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def three_copies():
    copies = [Copy() for _ in range(3)]
    for c in copies:
        c.start()
    try:
        yield copies
    finally:
        for c in copies:
            c.server.stop(0)


def test_every_copy_gets_work_and_stopping_two_of_them_fails_no_request():
    async def run(copies):
        address = "ipv4:" + ",".join(f"127.0.0.1:{c.port}" for c in copies)
        async with grpc.aio.insecure_channel(address, options=service.CHANNEL) as channel:
            routing = pb_grpc.RoutingStub(channel)
            await asyncio.gather(*(routing.FindRoutes(pb.FindRoutesRequest(), timeout=5) for _ in range(20)))
            await asyncio.sleep(0.2)
            for _ in range(60):
                await routing.FindRoutes(pb.FindRoutesRequest(), timeout=5)
            assert all(c.asked >= 15 for c in copies), [c.asked for c in copies]
            for i in range(300):                    # any failure raises here
                if i == 50:
                    copies[0].server.stop(0)        # at once, without finishing anything
                if i == 150:
                    copies[1].server.stop(1)
                if i == 200:
                    copies[0].start()               # and one comes back
                await asyncio.gather(*(routing.FindRoutes(pb.FindRoutesRequest(), timeout=5) for _ in range(4)))
    with three_copies() as copies:
        asyncio.run(run(copies))


ENDING = """
import time
from services.shared import telemetry
finish = telemetry.start("test")
with telemetry.step("something"):
    pass
began = time.monotonic()
finish()
assert time.monotonic() - began < 5
"""


def test_a_service_stops_quickly_and_quietly_when_nobody_collects_its_traces():
    nowhere = {"OTEL_EXPORTER_OTLP_TRACES_ENDPOINT": "http://127.0.0.1:1/v1/traces", "OTEL_EXPORTER_OTLP_METRICS_ENDPOINT": "http://127.0.0.1:1/numbers"}
    done = subprocess.run([sys.executable, "-c", ENDING], env={**os.environ, **nowhere}, cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert done.returncode == 0 and done.stderr == "", done.stderr
