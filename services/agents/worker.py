"""Takes notices from the table, one at a time, and gives them to the incident agent.

    python -m services.agents.worker

Only one of these runs at a time. If it is killed, the next one continues with the same notice, after the last finished step.
"""
import logging
import os
import signal
import time
from pathlib import Path

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg_pool import PoolTimeout

from services.shared import telemetry

from . import incident, model, store, tools

log = logging.getLogger("agents")
DATABASE_DOWN = (psycopg.OperationalError, PoolTimeout)


class Stop:
    """A plain yes or no. See StopSign in services/environment/worker.py for why this isn't a threading.Event."""
    asked = False

    def ask(self, *_):
        self.asked = True


def one_notice(pool, agent):
    """-> False if there was nothing to do"""
    with pool.connection() as db:
        notice = store.take(db)
    if notice is None:
        return False
    number = str(notice["id"])
    try:
        with telemetry.step("notice"):
            done = agent.handle({"id": number, "text": notice["text"], "sent_by": notice["sent_by"], "sent_at": notice["sent_at"].isoformat()})
    except (model.Busy, tools.Trouble) as problem:                  # what is finished is saved. The rest waits
        wait = problem.seconds if isinstance(problem, model.Busy) else 20
        log.warning("notice %s waits %.0f seconds: %s", number, wait, type(problem).__name__)
        with pool.connection() as db:
            store.later(db, number, wait)
        return True
    with pool.connection() as db:
        store.finish(db, number, done["status"], done["result"])
    log.info("notice %s: %s", number, done["status"])               # never the text
    return True


def run(pool, agent, stop, heartbeat=None):
    began = False
    while not stop.asked:
        if heartbeat:
            heartbeat.touch()
        try:
            if not began:
                with pool.connection() as db:
                    store.create_tables(db)
                    store.take_back(db)
                agent.graph.checkpointer.setup()
                began = True
            busy = one_notice(pool, agent)
        except DATABASE_DOWN as problem:
            log.warning("database: %s", type(problem).__name__)
            busy = False
        ends = time.monotonic() + (0 if busy else 2)
        while not stop.asked and time.monotonic() < ends:
            time.sleep(0.2)


def make(pool):
    def count_call(notice):
        with pool.connection() as db:
            return store.count_call(db, notice)
    door = tools.Door(os.environ.get("FOR_AGENTS_URL", "http://127.0.0.1:8003"))
    return incident.Agent(door, model.Model("incident"), count_call, PostgresSaver(pool))


def main():
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)            # it writes whole addresses, and ours hold road names
    logging.getLogger("psycopg.pool").setLevel(logging.ERROR)
    finish, stop = telemetry.start("agents-worker"), Stop()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, stop.ask)
    pool = store.connect(os.environ["DATABASE_URL"])
    pool.open()
    try:
        run(pool, make(pool), stop, Path(os.environ["HEARTBEAT"]) if os.environ.get("HEARTBEAT") else None)
    finally:
        pool.close()
        finish()


if __name__ == "__main__":
    main()
