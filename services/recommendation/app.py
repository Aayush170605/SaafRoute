"""The recommendation service: which route suits this person, and why.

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
from pydantic import AwareDatetime, BaseModel, Field, field_validator

from services.shared import events, telemetry

from . import mail, scoring, store, words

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
    app.state.preferences = store.Preferences(os.environ.get("DATABASE_URL", ""))
    await app.state.preferences.open()
    async with (grpc.aio.insecure_channel(os.environ.get("ROUTING_ADDR", "127.0.0.1:50051"), options=CHANNEL) as channel,
                httpx.AsyncClient(base_url=os.environ.get("ENVIRONMENT_URL", "http://127.0.0.1:8002"), timeout=2) as environment):
        app.state.routing = routing_pb2_grpc.RoutingStub(channel)
        app.state.health = health_pb2_grpc.HealthStub(channel)
        app.state.environment = environment
        yield
    await app.state.preferences.close()
    app.state.news.close()
    finish()


app = FastAPI(title="SaafRoute recommendation", lifespan=connected, telemetry=telemetry.FASTAPI_OFF)


telemetry.watch(app, log)


class Place(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


Traffic = Literal["", "quiet", "usual", "jammed"]


class Trip(BaseModel):
    start: Place
    end: Place
    departure: AwareDatetime | None = None              # now, if missing. Must include a time zone
    traffic: Traffic = ""


class Wanted(BaseModel):
    """Everything send-route accepts. There is no address and no link on purpose, so it can't be used for spam."""
    model_config = {"extra": "forbid"}
    start: Place
    end: Place
    stops: list[Place] = Field(max_length=3)
    traffic: Traffic = ""


class Priorities(BaseModel):
    ranking: list[Literal["time", "air", "safety", "noise"]]
    limit: float = Field(ge=0.05, le=0.5)               # most extra time: 0.10 is 10% longer

    @field_validator("ranking")
    @classmethod
    def each_once(cls, ranking):
        if sorted(ranking) != sorted(scoring.PRIORITIES):
            raise ValueError("ranking must have time, air, safety and noise, once each")
        return ranking


UserID = Annotated[str, Header(alias="X-User-ID", min_length=1)]
MaybeUserID = Annotated[str | None, Header(alias="X-User-ID")]
RequestID = Annotated[str, Header(alias="X-Request-ID")]


# --- Priorities ---
async def priorities_of(user):
    """-> (ranking, limit, where they came from: "yours", "usual" or "unavailable")"""
    usual = scoring.DEFAULT_RANKING, scoring.DEFAULT_LIMIT
    if not user:
        return *usual, "usual"
    try:
        with telemetry.step("read priorities"):
            saved = await app.state.preferences.get(user)
    except DATABASE_DOWN:
        return *usual, "unavailable"                    # still give a route, but the page says so
    return (*saved, "yours") if saved else (*usual, "usual")


@app.get("/me/preferences")
async def get_preferences(user: UserID):
    ranking, limit, source = await priorities_of(user)
    if source == "unavailable":
        raise HTTPException(503, "Your priorities can't be loaded right now. Try again in a moment.")
    return {"ranking": ranking, "limit": limit, "saved": source == "yours"}


@app.put("/me/preferences")
async def put_preferences(body: Priorities, user: UserID):
    try:
        await app.state.preferences.save(user, body.ranking, body.limit)
    except DATABASE_DOWN:
        raise HTTPException(503, "Your priorities can't be saved right now. Try again in a moment.") from None
    return {**body.model_dump(), "saved": True}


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
    ranking, limit, source = await priorities_of(user)
    reply = await ask_routing(trip, limit, request_id, trip.departure)
    with telemetry.step("score and explain"):
        answer = describe(reply, ranking, limit, dt.datetime.now(dt.timezone.utc), source == "yours")
    app.state.news.send(events.RECOMMENDED, for_statistics(trip, answer))
    return answer | {"priorities": {"ranking": ranking, "limit": limit, "source": source}}


def for_statistics(trip, answer):
    """What we recommended, with no person. Two decimals is about 1 km, so it names an area and not a house."""
    def area(p):
        return [round(p.lat, 2), round(p.lon, 2)]
    return {"from": area(trip.start), "to": area(trip.end), "traffic": answer["traffic"], "choices": len(answer["routes"]), "clear": answer["clear"],
            "recommended": answer["routes"][answer["recommended"]]["label"], "costs_version": answer["data"]["costs_version"]}


def ratios(route, fastest):
    a, b = route.totals, fastest.totals
    return {"time": scoring.ratio(a.minutes, b.minutes), "air": scoring.air_ratio(a.pm25_low, a.pm25_high, b.pm25_low, b.pm25_high),
            "safety": scoring.ratio(a.crashes, b.crashes), "noise": scoring.ratio(a.noisy_minutes, b.noisy_minutes)}


def describe(reply, ranking, limit, now, personal=True):
    fastest, result, used = reply.routes[0], [], {}
    for i, route in enumerate(reply.routes):
        used[route.label] = used.get(route.label, 0) + 1
        label = route.label if used[route.label] == 1 else f"{route.label}, option {used[route.label]}"
        line = [[lon / 1e6, lat / 1e6] for lat, lon in zip(route.line_lat, route.line_lon)]
        stops = [{"lat": round(p.lat, 6), "lon": round(p.lon, 6)} for p in route.stops]
        row = {"label": label, "minutes": round(route.totals.minutes, 1), "km": round(route.metres / 1000, 1), "line": line, "stops": stops,
               "google": words.google_link(line[0][::-1], line[-1][::-1], [(p["lat"], p["lon"]) for p in stops])}
        if i:
            change = {name: round(getattr(route.change, name), 4) for name in CHANGES}
            row |= {"change": change, "different": route.change.different,
                    "reason": words.reason(change, route.totals.minutes - fastest.totals.minutes, ranking)}
        result.append(row)
    choice = scoring.recommend([ratios(r, fastest) for r in reply.routes], ranking, limit)
    for row, score in zip(result, choice.scores):
        row["score"] = score
    labels, changes = [r["label"] for r in result], [r.get("change") for r in result]
    measured = dt.datetime.fromisoformat(reply.costs.pm25_time) if reply.costs.pm25_time else None
    return {"routes": result, "recommended": choice.route, "clear": choice.clear,
            "summary": words.summary(labels, changes, choice, ranking, limit, personal), "traffic": reply.traffic,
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
    ranking, limit, _ = await priorities_of(user)
    answer = describe(await ask_routing(body, limit, request_id), ranking, limit, dt.datetime.now(dt.timezone.utc))
    stops = [p.model_dump() for p in body.stops]
    route = next((r for r in answer["routes"] if r["stops"] == stops), None)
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
