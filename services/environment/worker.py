"""Keeps road costs fresh.

    python -m services.environment.worker          run until stopped
    python -m services.environment.worker --once   make one set of costs and stop

With Kafka (KAFKA_BROKERS is set) the work is a chain, and each step can stop and catch up later:

    new air reading -> [air.readings] -> this worker makes new costs, puts them in Redis -> [roads.costs] -> routing

Without Kafka this worker does it all alone, once an hour, and routing looks for new costs by itself. DATABASE_URL and
REDIS_URL are optional too. With none of them the costs go to a file, so the map works on a laptop without Docker.
"""
import datetime as dt
import json
import logging
import os
import signal
import sys
import time
from pathlib import Path

import psycopg
import redis
from confluent_kafka import KafkaException
from opentelemetry import metrics
from psycopg_pool import ConnectionPool, PoolTimeout

from services.shared import events, telemetry

from . import air, build, config, costs, export_map, fetch, incidents, pack, places, store

log = logging.getLogger("environment")
COSTS_FILE = config.RAW / "costs.bin"
HOUR, RETRY = 3600, 300
CHECK_REDIS = 30                # seconds
# What can go wrong for a while and then be fine again. Anything else is a mistake of ours and should stop the program.
FOR_A_WHILE = (psycopg.OperationalError, PoolTimeout, redis.RedisError, KafkaException)


def write_safely(path, data):
    """Write beside the file, then swap. A reader never sees half a file."""
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def newer(a, b):
    """The more recent of two readings. Either can be missing."""
    known = [r for r in (a, b) if r and r.get("pm25")]
    return max(known, key=lambda r: dt.datetime.fromisoformat(r["time"]), default=None)


class StopSign:
    """Set by Control+C or by whoever started us, sometimes both at the same moment.

    A threading.Event looks right for this, but it uses a lock. A second signal that arrives while the first one holds that
    lock then waits for itself, for ever. A plain yes or no can't get stuck.
    """
    asked = False

    def ask(self, *_):
        self.asked = True

    def is_set(self):
        return self.asked

    def wait(self, seconds):
        ends = time.monotonic() + seconds
        while not self.asked and (left := ends - time.monotonic()) > 0:
            time.sleep(min(left, 0.5))
        return self.asked


class Worker:
    def __init__(self, database_url="", redis_url="", save_files=True):
        self.pool = ConnectionPool(database_url, min_size=1, max_size=2, timeout=5, open=True, kwargs={
            "connect_timeout": 5, "options": "-c search_path=environment,public"}) if database_url else None
        self.cache = redis.Redis.from_url(redis_url, socket_timeout=5, socket_connect_timeout=5) if redis_url else None
        self.save_files = save_files
        self.road_map, self.speeds, _ = build.load()
        data, self.order = export_map.make(self.road_map)
        if save_files:
            write_safely(export_map.FILE, data)
        self.map_id = pack.unpack(pack.MAP, data)[0]["map_id"]
        self.last_version, self.last_costs, self.problems = 0, None, []

    def prepare_database(self):
        """Make the tables and store the road map. Does nothing if they are already there."""
        spots = json.loads(build.SPOTS.read_text()) if build.SPOTS.exists() else []
        noisy = [config.NOISY[k] for k in self.road_map.air_kind[self.order]]
        with self.pool.connection() as db:
            store.create_tables(db)
            if store.save_roads(db, self.map_id, self.road_map.edges.iloc[self.order], self.road_map.crashes[self.order], noisy, spots):
                log.info("stored the road map in the database")
            if found := places.load():
                store.save_places(db, found)

    def make_costs(self, reading, made_for=None):
        """New costs for every road, with the next number. Raises if they can't be stored. Then it is safe to try again.

        The order matters: first the costs, then the news about them. So nobody hears of costs that aren't there.
        """
        with telemetry.step("make road costs"):
            problems = self.problems_now() if self.pool else []
            version = max(int(time.time()), self.last_version + 1)      # always goes up, even after a restart
            data = costs.make(self.road_map, self.order, self.map_id, self.speeds, reading or {}, version, problems)
            self.last_version, self.last_costs = version, data
            if self.save_files:
                write_safely(COSTS_FILE, data)
            if self.cache:
                store.publish(self.cache, version, data)
            facts, _ = pack.unpack(pack.COSTS, data)
            if self.pool:
                with self.pool.connection() as db:
                    store.save_version(db, facts, made_for)
            self.problems = problems                    # only now: if something above failed, the next round tries again
        log.info("costs version %s, PM2.5 %s from %s, %s road problems", version, facts["pm25"], facts["pm25_time"] or "the yearly average", len(problems))

    def newest_reading(self):
        with self.pool.connection() as db:
            return store.newest_reading(db, air.STATION)

    # --- Road problems ---
    def problems_now(self):
        with self.pool.connection() as db:
            return incidents.in_force(db)

    def on_problems(self):
        """A problem was approved, has started or has ended. All three look the same from here: the list is different.

        That is simpler than a message for each of them, and it can't miss an end while we were away. -> True if there are new costs
        """
        if self.problems_now() == self.problems:
            return False
        self.make_costs(self.newest_reading())
        return True

    # --- One message ---
    def on_reading(self, event):
        """A new air reading was announced. -> True if it led to new costs"""
        with self.pool.connection() as db:
            if store.costs_made_for(db, event["id"]):
                log.info("this message came twice, so there is nothing to do")
                return False
        # Use the newest reading we know, not the one in the message. After a long stop, old messages arrive first.
        self.make_costs(self.newest_reading(), event["id"])
        return True

    def keep_redis_filled(self):
        """Redis can lose everything, for example after a crash. Then put the last costs back, or routing can't restart."""
        if self.cache and self.last_costs and not self.cache.exists(store.REDIS_KEY + ":version"):
            store.publish(self.cache, self.last_version, self.last_costs)
            log.info("Redis was empty, so costs version %s was put back", self.last_version)

    def run_once(self):
        """Everything in one go, without Kafka. -> True if all that is switched on worked"""
        fine = True
        live, note = air.fetch_live()
        if live and self.save_files:
            air.SAVED.write_text(json.dumps(live))
        elif not live:
            fine = False
            log.warning("no new air reading: %s", note)
        saved = json.loads(air.SAVED.read_text()) if air.SAVED.exists() else None
        reading = newer(live, saved)
        if self.pool:
            try:
                self.prepare_database()
                with self.pool.connection() as db:
                    if live:
                        store.save_reading(db, air.STATION, live)
                    reading = newer(reading, store.newest_reading(db, air.STATION))
            except FOR_A_WHILE as problem:              # keep going: the map matters more than the archive
                fine = False
                log.warning("database: %s", type(problem).__name__)
        try:
            self.make_costs(reading)
        except FOR_A_WHILE as problem:                  # the file is already written, so routing can use that
            fine = False
            log.warning("costs are only in the file: %s", type(problem).__name__)
        return fine

    def close(self):
        if self.pool:
            self.pool.close()


def listen(worker, brokers, stop, fetch_here=True, heartbeat=None):
    """Work with Kafka until told to stop. One loop does it all, so nothing here runs at the same time as something else.

    If Kafka stops, the news stays in the database, costs stay as they are, and all of it continues when Kafka is back.
    """
    prepared, started, receiver, waiting = False, False, None, None
    next_fetch = next_check = 0
    sender = events.SureSender(brokers)
    numbers = metrics.get_meter("saafroute").create_gauge("saafroute.news.waiting", description="News that Kafka hasn't confirmed yet")
    while not stop.is_set():
        if heartbeat:
            heartbeat.touch()                       # Kubernetes restarts us if this file gets old
        try:
            if not prepared:
                worker.prepare_database()
                prepared = True
            if fetch_here and time.monotonic() >= next_fetch:           # in Kubernetes a CronJob does this
                with worker.pool.connection() as db:
                    next_fetch = time.monotonic() + (HOUR if fetch.run(db) else RETRY)
            if not started:
                worker.make_costs(worker.newest_reading())              # don't wait for the next reading
                started = True
            worker.on_problems()                                        # every round, so about once a second
            if time.monotonic() >= next_check:
                worker.keep_redis_filled()
                next_check = time.monotonic() + CHECK_REDIS
            with worker.pool.connection() as db:
                numbers.set(store.news_waiting(db))
            if receiver is None:                    # first, because nothing can be sent to a topic that isn't there
                events.create_topics(brokers)
                receiver = events.Receiver(brokers, events.READINGS, "environment-costs")
            with worker.pool.connection() as db:
                store.send_news(db, sender)
            waiting = waiting or receiver.wait(1)
            if waiting:
                event = events.read(waiting)
                if event:
                    with telemetry.step("air reading arrived", parent=telemetry.picture_of(events.headers_of(waiting))):
                        worker.on_reading(event)
                receiver.done(waiting)              # only after the work is done, so a crash can't lose it
                waiting = None
        except FOR_A_WHILE as problem:
            log.warning("%s. Trying again", type(problem).__name__)
            stop.wait(2)
    if receiver:
        receiver.close()


def main():
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    logging.getLogger("psycopg.pool").setLevel(logging.ERROR)
    finish, stop = telemetry.start("environment-worker"), StopSign()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, stop.ask)
    setting = os.environ.get
    worker = Worker(setting("DATABASE_URL", ""), setting("REDIS_URL", ""), setting("SAVE_FILES", "yes") == "yes")
    brokers = setting("KAFKA_BROKERS", "")
    try:
        if brokers and worker.pool and "--once" not in sys.argv:
            listen(worker, brokers, stop, setting("FETCH_HERE", "yes") == "yes", Path(setting("HEARTBEAT")) if setting("HEARTBEAT") else None)
            return
        fine = worker.run_once()
        while "--once" not in sys.argv and not stop.wait(HOUR if fine else RETRY):
            fine = worker.run_once()
    finally:
        worker.close()
        finish()


if __name__ == "__main__":
    main()
