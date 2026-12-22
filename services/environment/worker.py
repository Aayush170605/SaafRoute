"""Keeps road costs fresh. Every hour: get the air reading, make a new cost snapshot, publish it.

    python -m services.environment.worker          run until stopped
    python -m services.environment.worker --once   make one snapshot and stop

DATABASE_URL and REDIS_URL are optional. Without them the snapshot still goes to a file, so the map works
on a laptop with no Docker. If one of them breaks, the others carry on.
"""
import datetime as dt
import json
import logging
import os
import signal
import sys
import threading
import time

import redis

from . import air, blackspots, build, config, costs, crashes, export_map, pack, places, store

log = logging.getLogger("environment")
COSTS_FILE = config.RAW / "costs.bin"
HOUR, RETRY = 3600, 300


def write_safely(path, data):
    """Write beside the file, then swap. A reader never sees half a file."""
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def newer(a, b):
    """The more recent of two readings. Either can be missing."""
    known = [r for r in (a, b) if r and r.get("pm25")]
    return max(known, key=lambda r: dt.datetime.fromisoformat(r["time"]), default=None)


class Worker:
    def __init__(self, database_url="", redis_url=""):
        self.database_url, self.cache = database_url, redis.Redis.from_url(redis_url, socket_timeout=5) if redis_url else None
        self.road_map, self.speeds, _ = build.load()
        data, self.order = export_map.make(self.road_map)
        write_safely(export_map.FILE, data)
        self.map_id = pack.unpack(pack.MAP, data)[0]["map_id"]
        self.roads_saved, self.last_version = False, 0

    def spots(self):
        mapped, _ = crashes.prepare(crashes.load())
        return blackspots.find(self.road_map.edges, mapped)

    def with_database(self, reading):
        """Store the new reading and return the newest one we know."""
        with store.connect(self.database_url) as db:
            if not self.roads_saved:
                store.create_tables(db)
                noisy = [config.NOISY[k] for k in self.road_map.air_kind[self.order]]
                if store.save_roads(db, self.map_id, self.road_map.edges.iloc[self.order],
                                    self.road_map.crashes[self.order], noisy, self.spots()):
                    log.info("stored the road map in the database")
                if found := places.load():
                    store.save_places(db, found)
                self.roads_saved = True
            if reading:
                store.save_reading(db, air.STATION, reading)
            return store.newest_reading(db, air.STATION)

    def run_once(self):
        """-> True if everything that is switched on worked"""
        fine = True
        live, note = air.fetch_live()
        if live:
            air.SAVED.write_text(json.dumps(live))
        else:
            fine = False
            log.warning("no new air reading: %s", note)
        saved = json.loads(air.SAVED.read_text()) if air.SAVED.exists() else None
        reading = newer(live, saved)
        if self.database_url:
            try:
                reading = newer(reading, self.with_database(live))
            except Exception as problem:            # keep going: the map matters more than the archive
                fine = False
                log.warning("database: %s", problem)

        version = max(int(time.time()), self.last_version + 1)      # always goes up, even after a restart
        data = costs.make(self.road_map, self.order, self.map_id, self.speeds, reading or {}, version)
        self.last_version = version
        write_safely(COSTS_FILE, data)
        facts, _ = pack.unpack(pack.COSTS, data)
        if self.cache:
            try:
                store.publish(self.cache, version, data)
            except redis.RedisError as problem:
                fine = False
                log.warning("redis: %s", problem)
        if self.database_url:
            try:
                with store.connect(self.database_url) as db:
                    store.save_version(db, facts)
            except Exception as problem:
                fine = False
                log.warning("database: %s", problem)
        log.info("costs version %s, PM2.5 %s from %s", version, facts["pm25"], facts["pm25_time"] or "the yearly average")
        return fine


def main():
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stop.set())
    worker = Worker(os.environ.get("DATABASE_URL", ""), os.environ.get("REDIS_URL", ""))
    fine = worker.run_once()
    while "--once" not in sys.argv and not stop.wait(HOUR if fine else RETRY):
        fine = worker.run_once()


if __name__ == "__main__":
    main()
