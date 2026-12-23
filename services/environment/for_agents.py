"""The only door between the incident agent and the roads (CP-23, CP-24).

    uvicorn services.environment.for_agents:app --port 8003

The agent reads text from strangers. So it gets a door of its own, on its own port, with four things behind it: three ways to
look, and one way to propose. There is no way to approve here, and in Kubernetes the agent can't reach the other port, where
that is possible. A trick in a notice can at worst put a wrong proposal in front of a reviewer.
"""
import contextlib
import logging
import os
import uuid
from typing import Annotated, Literal

import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from pydantic import AwareDatetime, BaseModel, Field

from services.shared import telemetry

from . import api, checks, incidents, names, places

log = logging.getLogger("for-agents")


@contextlib.asynccontextmanager
async def running(app):
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    finish = telemetry.start("environment-for-agents")
    app.state.db, app.state.places, app.state.roads = api.Database(os.environ.get("DATABASE_URL", "")), places.load(), None
    if app.state.db.pool:
        app.state.db.pool.open()
    yield
    if app.state.db.pool:
        app.state.db.pool.close()
    finish()


app = FastAPI(title="SaafRoute, for the agents", lifespan=running, telemetry=telemetry.FASTAPI_OFF)
telemetry.watch(app, log)
app.add_exception_handler(psycopg.OperationalError, api.database_down)
app.add_exception_handler(PoolTimeout, api.database_down)


def road_names(db):
    """{name: km}. Read once for each map, because the roads change only when the map is built again."""
    map_id = (db.execute("SELECT map_id FROM roads LIMIT 1").fetchone() or {}).get("map_id")
    if map_id is None:
        raise HTTPException(503, "The road map isn't loaded yet. Try again in a minute.")
    if app.state.roads is None or app.state.roads[0] != map_id:
        rows = db.execute("SELECT name, sum(metres) / 1000 AS km FROM roads WHERE name <> '' GROUP BY name").fetchall()
        app.state.roads = map_id, {r["name"]: round(r["km"], 1) for r in rows}
    return app.state.roads[1]


class Text(BaseModel):
    text: str = Field(max_length=1000)


@app.post("/names")
def names_in(body: Text):
    """Which of our roads and areas a text mentions. If there are none, the agent stops before it asks a model anything."""
    with app.state.db() as db:
        return {"mentioned": names.mentioned(body.text, list(road_names(db)), app.state.places)}


@app.get("/roads")
def find_road(q: Annotated[str, Query(max_length=100)], near: Annotated[str, Query(max_length=100)] = ""):
    """Up to five roads with a name like this, best first. `near` is a place on the road, if the notice names one."""
    place = names.find_place(near, app.state.places) if near else None
    with app.state.db() as db:
        known, found = road_names(db), []
        for name, score in names.closest(q, known, most=10):
            spot = incidents.put_on_road(db, place, name) if place else middle(db, name)
            found.append({"name": name, "score": score, "km": known[name], "lat": spot["lat"], "lon": spot["lon"],
                          "metres_from_place": round(spot["metres"]) if place else None})
    found.sort(key=lambda r: (-r["score"], r["metres_from_place"] if place else -r["km"]))
    best = {}
    for road in found:                                          # "Dinnur" and "Dinnuru Main Road" are one road. Keep the piece that fits best
        best.setdefault(names.simple(road["name"]), road)
    found = list(best.values())
    return {"place": place["name"] if place else None, "roads": found[:5]}


def middle(db, name):
    """A point on the road, near the middle of all its pieces. Used if the notice doesn't say where."""
    centre = db.execute("SELECT ST_Y(c) AS lat, ST_X(c) AS lon FROM (SELECT ST_Centroid(ST_Collect(line)) AS c FROM roads WHERE name = %s) x", (name,)).fetchone()
    return incidents.put_on_road(db, centre, name)


@app.get("/problems")
def problems(road: Annotated[str, Query(max_length=200)], lat: float, lon: float):
    """What people reported here in the last two hours, and what is approved. Never who, and never their notes."""
    with app.state.db() as db:
        rows = incidents.nearby(db, road, {"lat": lat, "lon": lon})
        return [{k: r[k] for k in ("id", "kind", "severity", "status", "reported_at")} for r in rows]


class Proposal(BaseModel):
    notice_id: uuid.UUID
    notice: str = Field(min_length=1, max_length=1000)
    sent_by: str = Field(min_length=1, max_length=100)          # who gave us the notice. Two people means two different names here
    kind: Literal[checks.KINDS]
    severity: Literal[checks.CLOSED, checks.SLOW]
    road: str = Field(min_length=1, max_length=200)
    lat: float
    lon: float
    metres: float = 300
    starts: AwareDatetime | None = None
    ends: AwareDatetime | None = None


@app.post("/proposals")
def propose(body: Proposal):
    """Runs the fixed checks. -> {"id", "status"} or 409 with the rule that was broken. Safe to send twice."""
    with app.state.db() as db:
        old = db.execute("SELECT id, status FROM incidents WHERE notice_id = %s", (body.notice_id,)).fetchone()
        if old:                                                 # the agent was stopped after proposing, and asks again
            return old
        try:
            if body.road not in road_names(db):
                raise checks.Refused("This road isn't on our map.")
            checks.change(body.kind, body.severity, body.metres)
            spot = incidents.put_on_road(db, {"lat": body.lat, "lon": body.lon}, body.road)
            if spot["metres"] > api.MAX_ROAD_METRES:
                raise checks.Refused("This point isn't on that road.")
            starts, ends, remark = checks.times(body.severity, body.starts, body.ends, incidents.now(db))
            same = [p for p in incidents.nearby(db, body.road, spot) if p["severity"] == body.severity]
            if any(p["status"] == "approved" or body.severity == checks.CLOSED or p["reported_by"] == body.sent_by for p in same):
                raise checks.Refused("This one is on the list already.")
        except checks.Refused as rule:
            return JSONResponse({"detail": str(rule)}, 409)
        found = {"kind": checks.fitting_kind(body.kind, body.severity), "severity": body.severity, "road_name": body.road, "lat": spot["lat"], "lon": spot["lon"], "metres": body.metres,
                 "starts": starts, "ends": ends, "remark": remark}
        row = incidents.add(db, found, body.sent_by, notice=body.notice, notice_id=body.notice_id)
        return {"id": row["id"], "status": row["status"]}


@app.get("/alive")
def alive():
    return {"alive": True}

