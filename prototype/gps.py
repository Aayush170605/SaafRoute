"""Real driving speeds from GPS tracks that OpenStreetMap volunteers have shared.

    python -m prototype.gps          fetch a few more pages, then print the drives
The server is run by volunteers and limits downloads, so we take a few pages at a time and stop as soon
as it says "too many requests". Every run adds to what is already saved.
"""
import time
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import requests

from services.environment import config

FOLDER = config.RAW / "osm_gps"
URL = "https://api.openstreetmap.org/api/0.6/trackpoints"
# Bellary Road from Hebbal to Yelahanka first, then the rest of the map.
AREAS = {"bellary": "77.585,13.05,77.605,13.10", "all": "77.54,13.02,77.66,13.15"}
TAG = "{http://www.topografix.com/GPX/1/0}"


def fetch(max_pages=6):
    """Save up to max_pages new pages. Returns a short message."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    wait_file, added = FOLDER / "wait_until.txt", 0
    if wait_file.exists() and time.time() < float(wait_file.read_text()):
        minutes = (float(wait_file.read_text()) - time.time()) / 60
        return f"the GPS server asked us to wait {minutes:.0f} more minutes"
    for area, box in AREAS.items():
        page = 0
        while added < max_pages:
            file = FOLDER / f"{area}_page_{page:03d}.gpx"
            if not file.exists():
                reply = requests.get(URL, params={"bbox": box, "page": page}, timeout=60)
                if reply.status_code == 429:
                    pause = int(reply.headers.get("Retry-After") or 3600)
                    wait_file.write_text(str(time.time() + pause))
                    return f"added {added} pages, then the server asked us to wait {pause // 60} minutes"
                reply.raise_for_status()
                if "<trkpt" not in reply.text:
                    break              # no more tracks in this area
                file.write_text(reply.text)
                added += 1
                time.sleep(2)
            page += 1
    return f"added {added} pages"


def read_points():
    rows = []
    for file in sorted(FOLDER.glob("*_page_*.gpx")):
        for number, part in enumerate(ET.parse(file).getroot().iter(TAG + "trkseg")):
            rows += [(f"{file.stem}:{number}", p.get("lat"), p.get("lon"), p.findtext(TAG + "time")) for p in part]
    points = pd.DataFrame(rows, columns=["track", "lat", "lon", "time"])
    points[["lat", "lon"]] = points[["lat", "lon"]].astype(float)
    points["time"] = pd.to_datetime(points["time"], utc=True)
    return points.dropna(subset=["time"])


def drives(points):
    """One row per real drive: when, how far, how fast. Walks, parked cars and repeats are dropped."""
    points = points.drop_duplicates(["track", "time"]).sort_values(["track", "time"])
    lat, lon = np.radians(points["lat"]), np.radians(points["lon"])
    same = points["track"].eq(points["track"].shift())
    metres = 6_371_000 * np.hypot(lat.diff(), lon.diff() * np.cos(lat))
    seconds = points["time"].diff().dt.total_seconds()
    ok = same & (seconds > 0) & (seconds <= 60) & (metres / seconds < 35)     # 35 m/s = 126 km/h
    steps = pd.DataFrame({"track": points["track"], "time": points["time"], "m": metres, "s": seconds})[ok]
    steps["kmh"] = steps["m"] / steps["s"] * 3.6
    table = steps.groupby("track").agg(start=("time", "min"), km=("m", "sum"), minutes=("s", "sum"),
                                       top_kmh=("kmh", lambda v: v.quantile(0.95)))
    table["km"] /= 1000
    table["minutes"] /= 60
    table["kmh"] = table["km"] / table["minutes"] * 60
    table["start"] = table["start"].dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    # Under 1 km is too short. A vehicle reaches 25 km/h at some point, a walker doesn't.
    table = table[(table["km"] >= 1) & (table["top_kmh"] >= 25)]
    # People sometimes upload the same drive several times. Keep the longest copy.
    return table.sort_values("km", ascending=False).drop_duplicates("start").sort_values("start").reset_index(drop=True)


if __name__ == "__main__":
    print("GPS:", fetch())
    table = drives(read_points())
    table["start"] = table["start"].dt.strftime("%a %d %b %Y %H:%M")
    print(table.round(1).to_string(index=False))
