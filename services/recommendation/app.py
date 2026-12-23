"""The recommendation service: puts the routes in this person's own order, and says why.

    uvicorn services.recommendation.app:app

Only the gateway can call it. The gateway has already checked who the user is, and says so in X-User-ID.
"""
import asyncio
import contextlib
import datetime as dt
import json
import logging
import os
import smtplib
import sys
from pathlib import Path
from typing import Annotated, Literal

import grpc
import httpx
import psycopg
from fastapi import FastAPI, Header, HTTPException
from grpc_health.v1 import health_pb2, health_pb2_grpc
from psycopg_pool import PoolTimeout
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, field_validator

from services.shared import events, telemetry

from . import mail, store, tags, words

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "proto" / "python"))  # the generated code imports itself by its plain name
import routing_pb2  # noqa: E402
import routing_pb2_grpc  # noqa: E402

log = logging.getLogger("recommendation")
OLD_AFTER = dt.timedelta(minutes=int(os.environ.get("OLD_AFTER_MINUTES") or 180))
STATUS = {grpc.StatusCode.INVALID_ARGUMENT: 400, grpc.StatusCode.NOT_FOUND: 404}
CHANGES = ("time", "pm25", "fumes", "crashes", "noise")
DATABASE_DOWN = (psycopg.OperationalError, PoolTimeout, store.NotSetUp)

# There are several copies of routing. gRPC keeps one connection open for a long time, so without "round_robin" every
# request would go to the same copy. And finding a route changes nothing, so if a copy stops, asking another one is safe.
CHANNEL = [
    ("grpc.service_config", json.dumps({
        "loadBalancingConfig": [{"round_robin": {}}],
        "methodConfig": [{"name": [{"service": "saafroute.routing.v1.Routing"}],
                          "retryPolicy": {"maxAttempts": 4, "initialBackoff": "0.05s", "maxBackoff": "0.5s", "backoffMultiplier": 2,
                                          "retryableStatusCodes": ["UNAVAILABLE"]}}]})),
    ("grpc.dns_min_time_between_resolutions_ms", 2000),     # look for new copies soon after one goes away
    ("grpc.max_reconnect_backoff_ms", 2000),
]


@contextlib.asynccontextmanager
async def connected(app):
    """One connection to routing, shared by every request. It reconnects by itself if routing restarts."""
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)        # it writes whole addresses, which hold places
    finish = telemetry.start("recommendation")
    app.state.news = events.QuickSender(os.environ.get("KAFKA_BROKERS", ""))
    app.state.profiles = store.Profiles(os.environ.get("DATABASE_URL", ""))
    await app.state.profiles.open()
    async with (grpc.aio.insecure_channel(os.environ.get("ROUTING_ADDR", "127.0.0.1:50051"), options=CHANNEL) as channel,
                httpx.AsyncClient(base_url=os.environ.get("ENVIRONMENT_URL", "http://127.0.0.1:8002"), timeout=2) as environment):
        app.state.routing = routing_pb2_grpc.RoutingStub(channel)
        app.state.health = health_pb2_grpc.HealthStub(channel)
        app.state.environment = environment
        yield
    await app.state.profiles.close()
    app.state.news.close()
    finish()


app = FastAPI(title="SaafRoute recommendation", lifespan=connected, telemetry=telemetry.FASTAPI_OFF)


telemetry.watch(app, log)


class Place(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


Traffic = Literal["", "quiet", "usual", "jammed"]


class Wanted(BaseModel):
    """Everything send-route accepts. There is no address and no link on purpose, so it can't be used for spam."""
    model_config = {"extra": "forbid"}
    start: Place
    end: Place
    tags: list[Literal[tags.TAGS]]                      # which route. Each tag is on one route only
    stops: list[Place] = Field(max_length=3)            # what they saw, to notice if the routes have changed
    traffic: Traffic = ""
    limit: float | None = Field(None, ge=0.05, le=0.5)  # the one that was used to find it. Normally the person's own


class Priorities(BaseModel):
    ranking: list[Literal[tags.TAGS]]                   # what matters most comes first
    limit: float = Field(ge=0.05, le=0.5)               # most extra time: 0.10 is 10% longer

    @field_validator("ranking")
    @classmethod
    def each_once(cls, ranking):
        if sorted(ranking) != sorted(tags.TAGS):
            raise ValueError(f"ranking must have {words.together(tags.TAGS)}, once each")
        return ranking


class Profile(Priorities):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] | None = None    # None leaves the saved name as it is


class Trip(BaseModel):
    start: Place
    end: Place
    departure: AwareDatetime | None = None              # now, if missing. Must include a time zone
    traffic: Traffic = ""
    priorities: Priorities | None = None                # only for this search. Nothing is saved


UserID = Annotated[str, Header(alias="X-User-ID", min_length=1)]
MaybeUserID = Annotated[str | None, Header(alias="X-User-ID")]
RequestID = Annotated[str, Header(alias="X-Request-ID")]


# --- What a person told us ---
async def profile_of(user):
    """-> {"name", "ranking", "limit", "source"}. The source is "yours", "usual" or "unavailable"."""
    usual = {"name": "", "ranking": list(tags.USUAL_ORDER), "limit": tags.USUAL_LIMIT, "source": "usual"}
    if not user:
        return usual
    try:
        with telemetry.step("read profile"):
            saved = await app.state.profiles.get(user)
    except DATABASE_DOWN:
        return usual | {"source": "unavailable"}        # still give routes, but the page says so
    return saved | {"source": "yours"} if saved else usual


@app.get("/me/preferences")
async def get_preferences(user: UserID):
    """`saved` is False for someone who is new. Then the page asks them its three questions."""
    got = await profile_of(user)
    if (source := got.pop("source")) == "unavailable":
        raise HTTPException(503, "Your preferences can't be loaded right now. Try again in a moment.")
    return got | {"saved": source == "yours"}


@app.put("/me/preferences")
async def put_preferences(body: Profile, user: UserID):
    try:
        await app.state.profiles.save(user, body.ranking, body.limit, body.name)
    except DATABASE_DOWN:
        raise HTTPException(503, "Your preferences can't be saved right now. Try again in a moment.") from None
    return {"saved": True}


# --- Routes ---
async def ask_routing(trip, limit, request_id, departure=None):
    ask = routing_pb2.FindRoutesRequest(start=trip.start.model_dump(), end=trip.end.model_dump(), limit=limit, traffic=trip.traffic)
    if departure:
        ask.departure.FromDatetime(departure.astimezone(dt.timezone.utc))
    try:
        with telemetry.step("ask routing", telemetry.SpanKind.CLIENT):
            return await app.state.routing.FindRoutes(ask, timeout=5, metadata=(("x-request-id", request_id), *telemetry.pass_on().items()))
    except grpc.aio.AioRpcError as problem:
        if problem.code() in STATUS:
            text = problem.details()
            raise HTTPException(STATUS[problem.code()], text[0].upper() + text[1:] + ".") from None
        raise HTTPException(503, "Route finding isn't available right now. Try again in a moment.") from None


@app.post("/routes")
async def find_routes(trip: Trip, user: MaybeUserID = None, request_id: RequestID = "-"):
    wanted = trip.priorities.model_dump() | {"source": "asked"} if trip.priorities else await profile_of(user)
    ranking, limit = wanted["ranking"], wanted["limit"]
    reply = await ask_routing(trip, limit, request_id, trip.departure)
    with telemetry.step("order and explain"):
        answer = describe(reply, trip, ranking, limit, dt.datetime.now(dt.timezone.utc))
    app.state.news.send(events.RECOMMENDED, for_statistics(trip, answer, ranking))
    return answer | {"priorities": {"ranking": ranking, "limit": limit, "source": wanted["source"]}}


def for_statistics(trip, answer, ranking):
    """What we recommended, with no person. Two decimals is about 1 km, so it names an area and not a house."""
    def area(p):
        return [round(p.lat, 2), round(p.lon, 2)]
    return {"from": area(trip.start), "to": area(trip.end), "traffic": answer["traffic"], "choices": len(answer["routes"]), "wish": ranking[0],
            "recommended": answer["routes"][0]["tags"], "costs_version": answer["data"]["costs_version"]}


def describe(reply, trip, ranking, limit, now):
    """The routes in this person's order. The first one is the recommended one."""
    fastest, routes = reply.routes[0], []
    start, end = ((p.lat, p.lon) for p in (trip.start, trip.end))
    for i in tags.in_order([r.tags for r in reply.routes], ranking):
        route = reply.routes[i]
        line = [[lon / 1e6, lat / 1e6] for lat, lon in zip(route.line_lat, route.line_lon)]
        stops = [{"lat": round(p.lat, 6), "lon": round(p.lon, 6)} for p in route.stops]
        has, km = sorted(route.tags, key=ranking.index), round(route.metres / 1000, 1)
        row = {"tags": has, "label": words.label(has), "minutes": round(route.totals.minutes, 1), "km": km, "via": words.together(route.via), "line": line, "stops": stops,
               "google": words.google_link(start, end, [(p["lat"], p["lon"]) for p in stops]), "careful": route.into_closed,
               "expect": words.expect(km, len(stops), not i, route.into_closed)}
        if i:                                           # the fastest route is what the others are compared with
            change = {name: round(getattr(route.change, name), 4) for name in CHANGES}
            row |= {"change": change, "different": route.change.different, "reason": words.reason(
                change, route.totals.minutes - fastest.totals.minutes, (route.metres - fastest.metres) / 1000, ranking)}
        routes.append(row)
    measured = dt.datetime.fromisoformat(reply.costs.pm25_time) if reply.costs.pm25_time else None
    return {"routes": routes, "summary": words.summary([r["tags"] for r in routes], ranking, limit), "traffic": reply.traffic,
            "metres_to_road": [round(reply.start_gap_metres), round(reply.end_gap_metres)],
            "data": {"costs_version": reply.costs.version, "costs_made": reply.costs.created.ToJsonString(),
                     "pm25": reply.costs.pm25 if measured else None, "pm25_time": measured.isoformat() if measured else None,
                     "old": measured is None or now - measured > OLD_AFTER}}


# --- Email a route to yourself ---
async def name_of(place, request_id):
    """Such as "near Jakkur (area)", or the position if nothing with a name is near."""
    try:
        reply = await app.state.environment.get("/places/near", params=place.model_dump(), headers={"X-Request-ID": request_id})
        if reply.status_code == 200:
            return f"near {reply.json()['name']} ({reply.json()['kind']})"
    except httpx.HTTPError:
        pass
    return f"{place.lat:.4f}, {place.lon:.4f}"


@app.post("/me/send-route")
async def send_route(body: Wanted, user: UserID, address: Annotated[str, Header(alias="X-User-Email", min_length=3)], request_id: RequestID = "-"):
    """The address comes from the token, through the gateway. The route is found again here, so the link is always ours."""
    if not mail.is_set_up():
        raise HTTPException(503, "Email isn't set up here. Use the QR code instead.")
    mine = await profile_of(user)
    limit = body.limit or mine["limit"]
    answer = describe(await ask_routing(body, limit, request_id), body, mine["ranking"], limit, dt.datetime.now(dt.timezone.utc))
    stops = [p.model_dump() for p in body.stops]
    route = next((r for r in answer["routes"] if set(r["tags"]) == set(body.tags) and r["stops"] == stops), None)
    if route is None:
        raise HTTPException(409, "The routes have changed since you searched. Search again, then send it.")
    start, end = await asyncio.gather(name_of(body.start, request_id), name_of(body.end, request_id))
    message = mail.write(address, os.environ.get("SMTP_FROM") or "SaafRoute <saafroute@localhost>", route, start, end,
                         route.get("reason", "This is the fastest route."))
    try:
        await asyncio.to_thread(mail.send, message)
    except (OSError, smtplib.SMTPException) as problem:
        log.warning("request_id=%s email failed: %s", request_id, type(problem).__name__)       # never the address
        raise HTTPException(503, "The email couldn't be sent. Use the QR code instead.") from None
    return {"sent": True}


@app.get("/alive")
async def alive():
    """This program itself works. Says nothing about the others, so trouble there can't get us restarted."""
    return {"alive": True}


@app.get("/ready")
async def ready():
    """Ready only when the routing service can answer."""
    try:
        answer = await app.state.health.Check(health_pb2.HealthCheckRequest(), timeout=2)
    except grpc.aio.AioRpcError:
        raise HTTPException(503, "routing isn't reachable") from None
    if answer.status != health_pb2.HealthCheckResponse.SERVING:
        raise HTTPException(503, "routing is still loading")
    return {"ready": True}
