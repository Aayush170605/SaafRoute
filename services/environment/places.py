"""Names people can search for: areas, bus stops, hospitals, colleges, malls, stations and offices."""
import json

import requests

from . import config
from .roads import SERVERS

FILE = config.RAW / "osm_places.json"
KINDS = {                       # OpenStreetMap tag -> the word we show
    "place": "area", "railway": "station", "shop": "mall", "landuse": "business area",
    "junction": "junction", "amenity": None, "highway": "bus stop", "office": "office",
}


def download():
    """Several small questions, because one big one makes the server time out."""
    if FILE.exists():
        return
    west, south, east, north = config.BOX
    box = f"({south},{west},{north},{east})"
    questions = [
        f'nwr["name"]["place"~"suburb|neighbourhood|quarter|village|town|locality"]{box};',
        f'nwr["name"]["amenity"~"^(hospital|college|university|bus_station)$"]{box};',
        f'nwr["name"]["shop"="mall"]{box};nwr["name"]["railway"~"^(station|halt)$"]{box};',
        f'node["name"]["highway"="bus_stop"]{box};',
        f'nwr["name"]["landuse"~"commercial|industrial"]{box};node["name"]["junction"]{box};',
    ]
    found = []
    for question in questions:
        for server in SERVERS:
            try:
                reply = requests.post(f"{server}/interpreter", timeout=40,
                                      data={"data": f"[out:json][timeout:25];({question});out center tags;"})
                found += reply.json()["elements"]
                break
            except (requests.RequestException, ValueError):
                continue
    if found:
        FILE.write_text(json.dumps(found))


def load():
    """-> [{"name", "kind", "lat", "lon"}], one entry per name and kind, areas first."""
    if not FILE.exists():
        return []
    seen = {}
    for item in json.loads(FILE.read_text()):
        tags, spot = item["tags"], item.get("center", item)
        tag = next((k for k in KINDS if k in tags), None)
        if tag is None or "lat" not in spot:
            continue
        kind = KINDS[tag] or tags[tag].replace("_", " ")
        name = tags.get("name:en") or tags["name"]
        seen.setdefault((name.lower(), kind), {"name": name, "kind": kind,
                                               "lat": round(spot["lat"], 5), "lon": round(spot["lon"], 5)})
    return sorted(seen.values(), key=lambda p: (p["kind"] != "area", p["name"].lower()))
