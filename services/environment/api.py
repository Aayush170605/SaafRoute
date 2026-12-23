"""The environment service's web API: places, the best time to leave, and road problems.

    uvicorn services.environment.api:app

Only the gateway can call it. The gateway has already checked who the user is, and says so in X-User-ID.
Without DATABASE_URL only place search and the best time work, which is enough for a laptop without Docker.
"""
import contextlib
import datetime as dt
import logging
import os
import uuid
from typing import Annotated, Literal

import psycopg
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout
from pydantic import BaseModel, Field

from services.shared import telemetry

from . import checks, config, incidents, names, places, store, usual_air

log = logging.getLogger("environment")
WEST, SOUTH, EAST, NORTH = config.BOX
MAX_ROAD_METRES = 100           # a report must be this close to a road we know
MAX_PLACE_METRES = 400
POINT = "ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)"


class Database:
    """A few connections, shared by all requests. Makes the tables the first time it is used."""
    def __init__(self, url):
        self.pool = ConnectionPool(url, min_size=1, max_size=5, timeout=3, open=False, kwargs={
            "row_factory": dict_row, "connect_timeout": 3, "options": "-c search_path=environment,public"}) if url else None
        self.ready = False

    @contextlib.contextmanager
    def __call__(self):
        if self.pool is None:
            raise HTTPException(503, "This needs the database, which isn't running.")
        with self.pool.connection() as link:
            if not self.ready:
                store.create_tables(link)
                self.ready = True
            yield link


@contextlib.asynccontextmanager
async def running(app):
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    finish = telemetry.start("environment")
    app.state.db = Database(os.environ.get("DATABASE_URL", ""))
    app.state.places = places.load()            # used when there is no database, and for names that are spelled differently
    if app.state.db.pool:
        app.state.db.pool.open()                # doesn't wait: the service starts even if the database is down
    yield
    if app.state.db.pool:
        app.state.db.pool.close()
    finish()


app = FastAPI(title="SaafRoute environment", lifespan=running, telemetry=telemetry.FASTAPI_OFF)


telemetry.watch(app, log)


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(PoolTimeout)
def database_down(request, problem):
    log.warning("database: %s", type(problem).__name__)
    return JSONResponse({"detail": "This isn't available right now. Try again in a moment."}, 503)


# --- Places ---
def best_first(found, text):
    return sorted(found, key=lambda p: (not p["name"].lower().startswith(text.lower()), p["kind"] != "area", len(p["name"]), p["name"]))[:8]


def tidy(found):
    return [{k: p[k] for k in ("name", "kind", "lat", "lon")} for p in found]


@app.get("/places")
def find_places(q: Annotated[str, Query(max_length=60)] = ""):
    """Up to 8 places. Names that start with the text come first, then areas, then short names. Without any text, some that
    people here know."""
    text = " ".join(q.split())
    if not text:
        return tidy(places.well_known(app.state.places))
    if app.state.db.pool is None:
        return tidy(best_first([p for p in app.state.places if text.lower() in p["name"].lower()], text))
    safe = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")       # these mean something in LIKE
    with app.state.db() as db:
        found = db.execute("""SELECT name, kind, ST_Y(place) AS lat, ST_X(place) AS lon FROM places WHERE name ILIKE %(any)s
                              ORDER BY name ILIKE %(first)s DESC, kind <> 'area', length(name), name LIMIT 8""",
                           {"any": f"%{safe}%", "first": f"{safe}%"}).fetchall()
    if not found and len(text) >= 2:                    # maybe it is in Kannada, or spelled a bit differently
        found = best_first([p for p in app.state.places if text in (p.get("kannada") or "")], text)
        if not found and len(text) >= 4 and (alike := names.find_place(text, app.state.places)):
            found = [alike]
    return tidy(found)


@app.get("/places/near")
def place_near(lat: float, lon: float):
    """The nearest place with a name. Used to write "near Jakkur" in an email. The gateway doesn't offer this."""
    with app.state.db() as db:
        row = db.execute(f"""SELECT name, kind, ST_Distance(place::geography, {POINT}::geography) AS metres
                             FROM places ORDER BY place <-> {POINT} LIMIT 1""", {"lat": lat, "lon": lon}).fetchone()
    if row is None or row["metres"] > MAX_PLACE_METRES:
        raise HTTPException(404, "No named place nearby.")
    return row


# --- Best time to leave ---
@app.get("/best-time")
def best_time():
    ahead = None
    if app.state.db.pool:
        with contextlib.suppress(psycopg.OperationalError, PoolTimeout), app.state.db() as db:      # without a database there are still the averages
            ahead = (db.execute("SELECT hours FROM air_forecast").fetchone() or {}).get("hours")
    return usual_air.best_time(dt.datetime.now(dt.timezone.utc), ahead)


# --- Road problems ---
Kind, Severity = Literal[checks.KINDS], Literal[checks.CLOSED, checks.SLOW]


class Report(BaseModel):
    kind: Kind
    lat: float = Field(ge=SOUTH, le=NORTH)
    lon: float = Field(ge=WEST, le=EAST)
    note: str = Field("", max_length=200)


class Approval(BaseModel):
    """What the reviewer changes. Anything left out stays as it was reported."""
    hours: int | None = Field(None, ge=1, le=24)        # every approved problem ends by itself
    kind: Kind | None = None
    severity: Severity | None = None
    metres: float | None = Field(None, ge=10, le=checks.FURTHEST)


UserID = Annotated[str, Header(alias="X-User-ID", min_length=1)]


@app.post("/reports", status_code=201)
def report(body: Report, user: UserID):
    with app.state.db() as db:
        road = incidents.put_on_road(db, {"lat": body.lat, "lon": body.lon})
        if road is None:
            raise HTTPException(503, "The road map isn't loaded yet. Try again in a minute.")
        if road["metres"] > MAX_ROAD_METRES:
            raise HTTPException(400, "There is no road here that we know. Pick a point on a road.")
        found = {"kind": body.kind, "severity": checks.SEVERITY[body.kind], "road_name": road["road_name"] or incidents.UNNAMED, "lat": road["lat"], "lon": road["lon"],
                 "metres": checks.REPORT_REACH if road["road_name"] else checks.UNNAMED_REACH, "starts": incidents.now(db)}
        row = incidents.add(db, found, user, note=body.note.strip())
        return {k: row[k] for k in ("id", "road_name", "status")}


@app.get("/incidents")
def shown():
    """What everyone may see: approved and not ended. Never the note or who reported it."""
    with app.state.db() as db:
        return incidents.current(db)


@app.get("/incidents/waiting")
def waiting():
    """For reviewers. The gateway checks the role."""
    with app.state.db() as db:
        return incidents.waiting(db)


def decided(db, incident, row):
    if row:
        return row
    known = db.execute("SELECT 1 FROM incidents WHERE id = %s", (incident,)).fetchone()
    raise HTTPException(409, "Someone has already decided this one.") if known else HTTPException(404, "There is no such report.")


@app.post("/incidents/{incident}/approve")
def approve(incident: uuid.UUID, body: Approval, user: UserID):
    with app.state.db() as db:
        try:
            return decided(db, incident, incidents.approve(db, incident, user, **body.model_dump()))
        except checks.Refused as rule:
            raise HTTPException(409, str(rule)) from None


@app.post("/incidents/{incident}/reject")
def reject(incident: uuid.UUID, user: UserID):
    with app.state.db() as db:
        return decided(db, incident, incidents.settle(db, incident, "rejected", user, "reviewer"))


@app.post("/incidents/{incident}/end")
def end(incident: uuid.UUID, user: UserID):
    """A reviewer says that it is over. Without this, a road that opens early stays closed until its time is up."""
    with app.state.db() as db:
        row = incidents.end(db, incident)
        if row is None:
            raise HTTPException(409, "This one isn't in force.")
        log.info("problem %s was ended early", row["id"])
        return row


@app.get("/alive")
@app.get("/ready")
def ready():
    """Also ready without the database: place search and the best time to leave then still work, or say why not."""
    return {"ready": True}
