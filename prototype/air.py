"""PM2.5 at Hebbal: the live reading from OpenAQ, or the last saved one if that isn't possible."""
import json
import os
import time

import pandas as pd
import requests
from dotenv import load_dotenv

from . import config

STATION, SENSOR = 6984, 12235249         # Hebbal, Bengaluru - KSPCB, and its PM2.5 sensor
SAVED = config.RAW / "last_air.json"
OLD_AFTER_HOURS = 3
_cache = {"until": 0.0, "value": None}


def is_valid(value):
    """The plan's rule: reject missing, zero, negative or above 500."""
    return value is not None and 0 < value <= 500


def fetch_live():
    load_dotenv(config.ROOT / ".env")
    key = (os.environ.get("OPENAQ_API_KEY") or "").strip()
    if not key:
        return None, "add OPENAQ_API_KEY to .env to get live air"
    try:
        reply = requests.get(f"https://api.openaq.org/v3/locations/{STATION}/latest",
                             headers={"X-API-Key": key}, timeout=15)
        reply.raise_for_status()
        for row in reply.json()["results"]:
            if row["sensorsId"] == SENSOR and is_valid(row["value"]):
                return {"pm25": row["value"], "time": row["datetime"]["local"]}, ""
        return None, "Hebbal has no valid reading right now"
    except requests.RequestException as problem:
        return None, f"OpenAQ didn't answer ({type(problem).__name__})"


def current():
    """Latest reading with its age. Asks OpenAQ at most once every 10 minutes."""
    if time.time() < _cache["until"]:
        reading, note = _cache["value"]
    else:
        reading, note = fetch_live()
        if reading:
            SAVED.write_text(json.dumps(reading))
        elif SAVED.exists():
            reading = json.loads(SAVED.read_text())
        _cache.update(until=time.time() + 600, value=(reading, note))
    if not reading:
        return {"pm25": None, "note": note}
    hours = (pd.Timestamp.now(tz="Asia/Kolkata") - pd.Timestamp(reading["time"])).total_seconds() / 3600
    return {**reading, "hours_old": round(hours, 1), "old": hours > OLD_AFTER_HOURS, "note": note}
