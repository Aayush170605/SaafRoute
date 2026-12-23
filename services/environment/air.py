"""PM2.5 at Hebbal: the live reading from OpenAQ, or the last saved one if that isn't possible."""
import os

import requests
from dotenv import load_dotenv

from . import config

STATION, SENSOR = 6984, 12235249         # Hebbal, Bengaluru - KSPCB, and its PM2.5 sensor
SAVED = config.RAW / "last_air.json"


def is_valid(value):
    """The plan's rule: reject missing, zero, negative or above 500."""
    return value is not None and 0 < value <= 500


def key():
    load_dotenv(config.ROOT / ".env")
    return (os.environ.get("OPENAQ_API_KEY") or "").strip()


def fetch_live():
    if not key():
        return None, "add OPENAQ_API_KEY to .env to get live air"
    try:
        reply = requests.get(f"https://api.openaq.org/v3/locations/{STATION}/latest",
                             headers={"X-API-Key": key()}, timeout=15)
        reply.raise_for_status()
        for row in reply.json()["results"]:
            if row["sensorsId"] == SENSOR and is_valid(row["value"]):
                return {"pm25": row["value"], "time": row["datetime"]["local"]}, ""
        return None, "Hebbal has no valid reading right now"
    except requests.RequestException as problem:
        return None, f"OpenAQ didn't answer ({type(problem).__name__})"
