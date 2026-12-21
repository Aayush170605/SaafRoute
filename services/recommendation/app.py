"""The web API. It asks the routing service for routes and adds words to the numbers.

    uvicorn services.recommendation.app:app

Phase 3 puts the gateway in front of this and adds each person's priorities.
"""
import contextlib
import datetime as dt
import os
import sys
from pathlib import Path
from typing import Literal

import grpc
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from grpc_health.v1 import health_pb2, health_pb2_grpc
from pydantic import AwareDatetime, BaseModel, Field

from prototype import places

from . import words

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "proto" / "python"))      # the generated code imports itself by its plain name
import routing_pb2  # noqa: E402
import routing_pb2_grpc  # noqa: E402

OLD_AFTER = dt.timedelta(hours=3)
STATUS = {grpc.StatusCode.INVALID_ARGUMENT: 400, grpc.StatusCode.NOT_FOUND: 404}


@contextlib.asynccontextmanager
async def connected(app):
    """One connection to routing, shared by every request. It reconnects by itself if routing restarts."""
    async with grpc.aio.insecure_channel(os.environ.get("ROUTING_ADDR", "127.0.0.1:50051")) as channel:
        app.state.routing = routing_pb2_grpc.RoutingStub(channel)
        app.state.health = health_pb2_grpc.HealthStub(channel)
        yield


app = FastAPI(title="SaafRoute", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=connected)
known_places = places.load()


class Place(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Trip(BaseModel):
    start: Place
    end: Place
    departure: AwareDatetime | None = None              # now, if missing. Must include a time zone
    limit: float = Field(0.30, gt=0, le=1)              # most extra time: 0.10 is 10% longer
    traffic: Literal["", "quiet", "usual", "jammed"] = ""


@app.post("/api/routes")
async def find_routes(trip: Trip):
    ask = routing_pb2.FindRoutesRequest(start=trip.start.model_dump(), end=trip.end.model_dump(), limit=trip.limit, traffic=trip.traffic)
    if trip.departure:
        ask.departure.FromDatetime(trip.departure.astimezone(dt.timezone.utc))
    try:
        reply = await app.state.routing.FindRoutes(ask, timeout=5)
    except grpc.aio.AioRpcError as problem:
        if problem.code() in STATUS:
            text = problem.details()
            raise HTTPException(STATUS[problem.code()], text[0].upper() + text[1:] + ".") from None
        raise HTTPException(503, "Route finding isn't available right now. Try again in a moment.") from None
    return describe(reply, dt.datetime.now(dt.timezone.utc))


def describe(reply, now):
    fastest, changes, result, used = reply.routes[0], [], [], {}
    for i, route in enumerate(reply.routes):
        used[route.label] = used.get(route.label, 0) + 1
        label = route.label if used[route.label] == 1 else f"{route.label}, option {used[route.label]}"
        line = [[lon / 1e6, lat / 1e6] for lat, lon in zip(route.line_lat, route.line_lon)]
        row = {"label": label, "minutes": round(route.totals.minutes, 1), "km": round(route.metres / 1000, 1), "line": line,
               "google": words.google_link(line[0][::-1], line[-1][::-1], [(p.lat, p.lon) for p in route.stops])}
        if i:
            change = {name: round(getattr(route.change, name), 4) for name in ("time", "pm25", "fumes", "crashes", "noise")}
            changes.append({**change, "different": route.change.different})
            row |= {"change": change, "different": route.change.different,
                    "reason": words.reason(change, route.totals.minutes - fastest.totals.minutes)}
        result.append(row)
    measured = dt.datetime.fromisoformat(reply.costs.pm25_time) if reply.costs.pm25_time else None
    return {"routes": result, "suggested": words.suggest(changes), "traffic": reply.traffic,
            "metres_to_road": [round(reply.start_gap_metres), round(reply.end_gap_metres)],
            "data": {"costs_version": reply.costs.version, "costs_made": reply.costs.created.ToJsonString(),
                     "pm25": reply.costs.pm25 if measured else None, "pm25_time": measured.isoformat() if measured else None,
                     "old": measured is None or now - measured > OLD_AFTER}}


@app.get("/api/places")
def list_places():
    return known_places


@app.get("/api/ready")
async def ready():
    """Ready only when the routing service can answer."""
    try:
        answer = await app.state.health.Check(health_pb2.HealthCheckRequest(), timeout=2)
    except grpc.aio.AioRpcError:
        raise HTTPException(503, "routing isn't reachable") from None
    if answer.status != health_pb2.HealthCheckResponse.SERVING:
        raise HTTPException(503, "routing is still loading")
    return {"ready": True}


# On a laptop this also serves the finished web page. In Kubernetes the page has its own container.
if (ROOT / "web" / "dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "web" / "dist", html=True))
