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

from services.shared import events, telemetry

from . import config, places, store, usual_air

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
    app.state.places = places.load()            # used only when there is no database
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
@app.get("/places")
def find_places(q: Annotated[str, Query(max_length=60)] = ""):
    """Up to 8 places. Names that start with the text come first, then areas, then short names."""
    text = " ".join(q.split())
    if app.state.db.pool is None:
        found = [p for p in app.state.places if text.lower() in p["name"].lower()]
        return sorted(found, key=lambda p: (not p["name"].lower().startswith(text.lower()), p["kind"] != "area", len(p["name"]), p["name"]))[:8]
    safe = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")       # these mean something in LIKE
    with app.state.db() as db:
        return db.execute("""SELECT name, kind, ST_Y(place) AS lat, ST_X(place) AS lon FROM places WHERE name ILIKE %(any)s
                             ORDER BY name ILIKE %(first)s DESC, kind <> 'area', length(name), name LIMIT 8""",
                          {"any": f"%{safe}%", "first": f"{safe}%"}).fetchall()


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
    return usual_air.best_time(dt.datetime.now(dt.timezone.utc))


# --- Road problems ---
class Report(BaseModel):
    kind: Literal["closed", "flooded", "roadwork", "crash", "slow"]
    lat: float = Field(ge=SOUTH, le=NORTH)
    lon: float = Field(ge=WEST, le=EAST)
    note: str = Field("", max_length=200)


class Approval(BaseModel):
    hours: int = Field(4, ge=1, le=24)          # every approved problem ends by itself


UserID = Annotated[str, Header(alias="X-User-ID", min_length=1)]
SHOWN = "id, kind, road_name, ST_Y(place) AS lat, ST_X(place) AS lon"


@app.post("/reports", status_code=201)
def report(body: Report, user: UserID):
    where = {"lat": body.lat, "lon": body.lon}
    with app.state.db() as db:
        road = db.execute(f"""SELECT name, ST_Distance(line::geography, {POINT}::geography) AS metres
                              FROM roads ORDER BY line <-> {POINT} LIMIT 1""", where).fetchone()
        if road is None:
            raise HTTPException(503, "The road map isn't loaded yet. Try again in a minute.")
        if road["metres"] > MAX_ROAD_METRES:
            raise HTTPException(400, "There is no road here that we know. Pick a point on a road.")
        made = db.execute(f"""INSERT INTO incidents (kind, note, road_name, place, reported_by)
                              VALUES (%(kind)s, %(note)s, %(road)s, {POINT}, %(user)s) RETURNING id, road_name, status""",
                          {**where, "kind": body.kind, "note": body.note.strip(), "road": road["name"] or "Unnamed road", "user": user}).fetchone()
        # Never the note or the reporter: a message stays in Kafka for days, and every service can read it.
        store.announce(db, events.REPORTED, {"id": str(made["id"]), "kind": body.kind, "road_name": made["road_name"], **where})
        return made


@app.get("/incidents")
def incidents():
    """What everyone may see: approved and not ended. Never the note or who reported it."""
    with app.state.db() as db:
        return db.execute(f"SELECT {SHOWN}, ends_at FROM incidents WHERE status = 'approved' AND ends_at > now() ORDER BY ends_at").fetchall()


@app.get("/incidents/waiting")
def waiting():
    """For reviewers. The gateway checks the role."""
    with app.state.db() as db:
        return db.execute(f"SELECT {SHOWN}, note, reported_at FROM incidents WHERE status = 'waiting' ORDER BY reported_at LIMIT 100").fetchall()


def decide(incident, user, status, hours=None):
    with app.state.db() as db:
        # "status = 'waiting'" means two reviewers can't both decide.
        row = db.execute(f"""UPDATE incidents SET status = %s, decided_by = %s, decided_at = now(), ends_at = now() + make_interval(hours => %s)
                             WHERE id = %s AND status = 'waiting' RETURNING {SHOWN}, status, ends_at""",
                         (status, user, hours, incident)).fetchone()
        if row:
            if status == "approved":
                store.announce(db, events.APPROVED, {"id": str(row["id"]), "ends_at": row["ends_at"].isoformat(),
                                                     **{k: row[k] for k in ("kind", "road_name", "lat", "lon")}})
            return row
        known = db.execute("SELECT 1 FROM incidents WHERE id = %s", (incident,)).fetchone()
    raise HTTPException(409, "Someone has already decided this one.") if known else HTTPException(404, "There is no such report.")


@app.post("/incidents/{incident}/approve")
def approve(incident: uuid.UUID, body: Approval, user: UserID):
    return decide(incident, user, "approved", body.hours)


@app.post("/incidents/{incident}/reject")
def reject(incident: uuid.UUID, user: UserID):
    return decide(incident, user, "rejected")


@app.get("/alive")
@app.get("/ready")
def ready():
    """Also ready without the database: place search and the best time to leave then still work, or say why not."""
    return {"ready": True}
