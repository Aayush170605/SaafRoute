"""The agents service's web API: hand in a notice, see what became of it, and ask the trip assistant.

    uvicorn services.agents.api:app --port 8004

Only the gateway can call it. The gateway has already checked who the user is, and says so in X-User-ID.
"""
import contextlib
import datetime as dt
import logging
import os
from typing import Annotated, Literal

import psycopg
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, Field

from services.shared import telemetry

from . import assistant, model, store, tools, trips

log = logging.getLogger("agents")


@contextlib.asynccontextmanager
async def running(app):
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)            # it writes whole addresses, and ours can hold places
    finish = telemetry.start("agents")
    url = os.environ.get("DATABASE_URL", "")
    app.state.pool, app.state.tables = store.connect(url) if url else None, False
    if app.state.pool:
        app.state.pool.open()                                       # doesn't wait: the assistant needs no database
    app.state.model = model.Model("assistant", patience=12)
    app.state.public = tools.Public(os.environ.get("GATEWAY_URL", "http://127.0.0.1:8000"))
    yield
    app.state.model.close()
    app.state.public.close()
    if app.state.pool:
        app.state.pool.close()
    finish()


app = FastAPI(title="SaafRoute agents", lifespan=running, telemetry=telemetry.FASTAPI_OFF)
telemetry.watch(app, log)
UserID = Annotated[str, Header(alias="X-User-ID", min_length=1)]


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(PoolTimeout)
def database_down(request, problem):
    log.warning("database: %s", type(problem).__name__)
    return JSONResponse({"detail": "This isn't available right now. Try again in a moment."}, 503)


@contextlib.contextmanager
def database():
    if app.state.pool is None:
        raise HTTPException(503, "This needs the database, which isn't running.")
    with app.state.pool.connection() as db:
        if not app.state.tables:
            store.create_tables(db)
            app.state.tables = True
        yield db


# --- Notices, for reviewers. The gateway checks the role ---
class Notice(BaseModel):
    text: str = Field(min_length=10, max_length=1000)


@app.post("/notices", status_code=202)
def hand_in(body: Notice, user: UserID):
    """The worker reads it in the background. Look at GET /notices to see what became of it."""
    with database() as db:
        return store.add(db, body.text.strip(), user)


@app.get("/notices")
def notices():
    with database() as db:
        return store.newest(db)


# --- The trip assistant ---
class Usual(BaseModel):
    """The person's own answers, which the page knows already. So this service never has to look them up."""
    ranking: list[Literal[tuple(trips.WISHES)]] = Field(min_length=4, max_length=4)
    limit: float = Field(ge=0.05, le=0.5)


class Message(BaseModel):
    text: str = Field(min_length=2, max_length=assistant.LONGEST)
    before: assistant.Ask | None = None                             # the "form" of the last answer, for follow-up questions
    usual: Usual | None = None


@app.post("/assistant")
def ask(body: Message, user: UserID):
    """Nothing is stored. The text goes to the model, and the page says so."""
    if not app.state.model.ready:
        raise HTTPException(503, "The assistant isn't set up here: it needs a free Groq key in .env. The two search boxes work without it.")
    now = dt.datetime.now(dt.timezone.utc)
    try:
        form = assistant.understand(app.state.model, body.text, now, body.before)
        return assistant.answer(form, app.state.public, now, body.usual.model_dump() if body.usual else None)
    except model.Busy:
        raise HTTPException(503, "The assistant is busy. Use the two search boxes, or try again later.") from None
    except model.Unusable:
        raise HTTPException(503, "The assistant didn't understand that. Try other words, or use the two search boxes.") from None
    except tools.Trouble as trouble:
        raise HTTPException(400 if trouble.known else 503, str(trouble) if trouble.known else "Routes aren't available right now. Try again in a moment.") from None


@app.get("/alive")
@app.get("/ready")
def ready():
    return {"ready": True}
