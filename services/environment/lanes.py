"""Lanes: the private roads inside campuses, tech parks and gated layouts (docs/decisions.md, D41).

The public road map leaves them out, because nobody may drive through them. But many trips start or end there. Without lanes, a
trip from a college began at the nearest street in a straight line, and that street was behind the campus wall.

The public map stays exactly as it is. The lanes are added beside it in groups, about one for each campus or layout. A trip may
only use the groups where it starts or ends, so nobody is sent through a campus as a short cut.
"""
import json
from collections import Counter, defaultdict
from itertools import pairwise

import geopandas as gpd
import numpy as np
import osmnx as ox
import pandas as pd
import shapely
from scipy.spatial import cKDTree

from . import config, osm, roads

FILE = config.RAW / "osm_lanes.json"
TOUCHES = 0.5               # metres. Closer than this, a lane meets the road. A larger number could connect them through a wall
METRES_PER_DEGREE = 111_195


def download():
    """In four parts, because one big question makes the servers time out. -> True if the lanes are here"""
    if FILE.exists():
        return True
    west, south, east, north = config.BOX
    lon, lat, found = (west + east) / 2, (south + north) / 2, {}
    for box in ((south, west, lat, lon), (south, lon, lat, east), (lat, west, north, lon), (lat, lon, north, east)):
        part = osm.ask(f"""(way["highway"="service"]["access"!="no"]["service"!="emergency_access"]{box};
                            way["highway"~"^(residential|living_street|unclassified|tertiary)$"]["access"="private"]{box};);out body geom;""")
        if part is None:
            return False
        found |= {way["id"]: way for way in part}           # a way that crosses into the next part comes twice
    FILE.write_text(json.dumps(list(found.values())))
    return True


def add(junctions, edges):
    """The public map and the lanes in one -> (junctions, edges). The public ones come first and don't change.

    Two new columns: "lane" is 0 on a public road, and the number of its group on a lane. "copy_of" is the number of a public road
    if this is a copy of it, see gates(), else -1.
    """
    edges = edges.assign(lane=0, copy_of=-1)
    ways = json.loads(FILE.read_text()) if FILE.exists() else []
    if not ways:
        return junctions, edges
    home = dict(zip(junctions["osmid"], zip(junctions["x"], junctions["y"])))      # our junctions win, if somebody has moved one on the map since
    spots = {n: home.get(n, (p["lon"], p["lat"])) for way in ways for n, p in zip(way["nodes"], way["geometry"])}
    same, copies = gates(spots, edges)
    spots |= {n: home[junction] for n, junction in same.items()}
    pieces = copies + cut(ways, spots, {*same, *(n for p in copies for n in (p["u"], p["v"]))})
    lanes = pd.DataFrame([p | {"u": same.get(p["u"], p["u"]), "v": same.get(p["v"], p["v"])} for p in pieces])

    # Keep a lane only if a car can get in from a public road, and out again.
    public, onward, back = set(junctions["osmid"]), defaultdict(list), defaultdict(list)
    for u, v in zip(lanes["u"], lanes["v"]):
        onward[u].append(v)
        back[v].append(u)
    useful = reached(public, onward) & reached(public, back)
    lanes = lanes[lanes["u"].isin(useful) & lanes["v"].isin(useful) & (lanes["u"] != lanes["v"])].reset_index(drop=True)
    lanes["lane"] = groups(lanes, public)
    lanes = lanes[lanes["lane"].isin(lanes["lane"][lanes["copy_of"] < 0])]      # else only the gate is left, and nothing behind it
    if lanes.empty:
        return junctions, edges

    everything = pd.concat([edges, gpd.GeoDataFrame(lanes, crs=4326)], ignore_index=True)
    everything["beside_major"] = roads.beside_major(everything)         # a lane beside a highway has the highway's air, like any road (D4)
    new = [n for n in dict.fromkeys([*lanes["u"], *lanes["v"]]) if n not in public]
    x, y = np.array([spots[n] for n in new]).T
    return pd.concat([junctions, pd.DataFrame({"osmid": new, "y": y, "x": x})], ignore_index=True), everything


def piece(u, v, line, like=None):
    """One direction of one piece of lane. `like` is the public road that it is a part of, if it is a copy of one."""
    lon, lat = np.array(line).T
    metres = float(ox.distance.great_circle(lat[:-1], lon[:-1], lat[1:], lon[1:]).sum())
    row = {"u": u, "v": v, "length": metres, "geometry": shapely.LineString(line), "road_type": "residential", "highway": "service",
           "name": None, "oneway": False, "ends_at_signal": False, "crash_risk": 0.0, "copy_of": -1}
    if like is not None:
        row |= {"road_type": like.road_type, "highway": like.highway, "oneway": like.oneway, "crash_risk": like.crash_risk * metres / like.length,
                "ends_at_signal": like.ends_at_signal and v == like.v, "copy_of": like.Index}
    return row


def gates(spots, edges):
    """Finds where the lanes meet the public roads -> ({lane point: junction}, copies of public roads)

    At a junction the two points are simply the same one. In the middle of a road there is no junction to go to. There the lane
    gets its own copy of that road: from the gate to the next junction, and from the junction before it to the gate. The gate
    itself moves onto the road, less than half a metre.
    """
    points, owner = shapely.get_coordinates(edges.geometry.to_numpy(), return_index=True)
    first = np.searchsorted(owner, np.arange(len(edges) + 1))           # road r has the points first[r] up to first[r + 1]
    scale = np.array([np.cos(np.radians(points[0, 1])), 1]) * METRES_PER_DEGREE
    near = cKDTree(points * scale).query_ball_point(np.array(list(spots.values())) * scale, TOUCHES)
    same, copies, table = {}, [], list(edges.itertuples())
    for n, found in zip(spots, near):
        here = [(table[owner[i]], i, first[owner[i]], first[owner[i] + 1]) for i in found]
        ends = [road.u if i == start else road.v for road, i, start, stop in here if i in (start, stop - 1)]
        if ends:
            same[n] = ends[0]
            continue
        if here:
            spots[n] = tuple(points[here[0][1]])
        for road, i, start, stop in here:
            copies += [piece(road.u, n, [*points[start:i], spots[n]], road), piece(n, road.v, [spots[n], *points[i + 1:stop]], road)]
    return same, copies


def cut(ways, spots, gates):
    """Cuts every way where another one joins it, and at the gates -> one piece for each direction you may drive"""
    used = Counter(n for way in ways for n in way["nodes"])
    pieces = []
    for way in ways:
        nodes, tags = way["nodes"], way["tags"]
        ends = [i for i, n in enumerate(nodes) if i in (0, len(nodes) - 1) or used[n] > 1 or n in gates]
        backwards = tags.get("oneway") == "-1"              # one way, against the direction it was drawn in
        oneway = backwards or tags.get("oneway") in ("yes", "true", "1") or tags.get("junction") == "roundabout"
        for a, b in pairwise(ends):
            line = [spots[n] for n in nodes[a:b + 1]]
            if not backwards:
                pieces.append(piece(nodes[a], nodes[b], line) | {"oneway": oneway})
            if backwards or not oneway:
                pieces.append(piece(nodes[b], nodes[a], line[::-1]) | {"oneway": oneway})
    return pieces


def reached(starts, links):
    """Everything you can get to from the starts."""
    seen, todo = set(starts), list(starts)
    while todo:
        new = [n for n in links.get(todo.pop(), ()) if n not in seen]
        seen.update(new)
        todo += new
    return seen


def groups(lanes, public):
    """Lanes that hang together are one group, until they meet a public junction -> the number of the group for each lane, from 1"""
    links = defaultdict(list)
    for u, v in zip(lanes["u"], lanes["v"]):
        if u not in public and v not in public:
            links[u].append(v)
            links[v].append(u)
    number, last, found = {}, 0, []
    for u, v in zip(lanes["u"], lanes["v"]):
        inside = next((n for n in (u, v) if n not in public), frozenset((u, v)))      # a lane between two public junctions is a group of its own
        if inside not in number:
            last += 1
            number |= dict.fromkeys(reached([inside], links), last)
        found.append(number[inside])
    return found
