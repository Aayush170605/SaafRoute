"""Get the newest air reading, save it and announce it, and make a new forecast. Kubernetes runs this once an hour (a CronJob).

    python -m services.environment.fetch            announce it only if it is new
    python -m services.environment.fetch --again    announce it anyway, so new costs are made. Used by the failure tests
"""
import logging
import os
import sys

from services.shared import telemetry

from . import air, forecast, store

log = logging.getLogger("environment")


def run(db, again=False):
    """-> True if OpenAQ gave us a good reading"""
    with telemetry.step("fetch air reading"):
        live, note = air.fetch_live()
        if live is None and again:
            live = store.newest_reading(db, air.STATION)        # nothing new, but "again" is about what we already know
        if live is None:
            log.warning("no new air reading: %s", note)
            return False
        announced = store.save_reading(db, air.STATION, live, again)
        log.info("PM2.5 %s from %s, %s", live["pm25"], live["time"], "announced" if announced else "which we already had")
    with telemetry.step("make the forecast"):
        if ahead := forecast.make():
            store.save_forecast(db, ahead)
            log.info("a new forecast, from %s", min(ahead))
    return True


def main():
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    finish = telemetry.start("environment-fetch")
    try:
        with store.connect(os.environ["DATABASE_URL"]) as db:
            store.create_tables(db)
            return 0 if run(db, "--again" in sys.argv) else 1
    finally:
        finish()


if __name__ == "__main__":
    sys.exit(main())
