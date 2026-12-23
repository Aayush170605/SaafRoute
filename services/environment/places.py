"""Names people can search for: areas, bus stops, hospitals, colleges, malls, stations and offices."""
import json

import requests

from . import config

FILE = config.RAW / "osm_places.json"
KINDS = {                       # OpenStreetMap tag -> the word we show
    "place": "area", "railway": "station", "shop": "mall", "landuse": "business area",
    "junction": "junction", "amenity": None, "highway": "bus stop", "office": "office",
}

# Shown before someone has typed anything. Our own pick, one or two of each kind. It isn't counted from what people search for.
WELL_KNOWN = ("Hebbal", "Yelahanka", "Jakkur", "Manyata Tech Park", "Phoenix Mall of Asia", "Bhartiya Mall", "Aster CMI Hospital", "Yelahanka Junction")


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
        for server in config.OSM_SERVERS:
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
    """-> [{"name", "kind", "lat", "lon", "kannada"}], one entry per name and kind, areas first."""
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
                                               "lat": round(spot["lat"], 5), "lon": round(spot["lon"], 5),
                                               "kannada": tags.get("name:kn") or ""})
    return sorted(seen.values(), key=lambda p: (p["kind"] != "area", p["name"].lower()))


def well_known(places):
    """The places of WELL_KNOWN that are on the map, in that order. If two have the same name, the first in `places`, so an area
    and not its bus stop."""
    named = {p["name"]: p for p in reversed(places)}
    return [named[n] for n in WELL_KNOWN if n in named]
