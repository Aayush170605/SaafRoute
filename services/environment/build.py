"""Build everything the map needs: roads, crash risk and speeds.

    python -m services.environment.build            build only what is missing
    python -m services.environment.build --fresh    build again from the raw downloads
"""
import json
import sys
import time

import geopandas as gpd
import pandas as pd

from . import blackspots, config, crashes, places, roads
from .roadmap import RoadMap, random_trips

ROADS, JUNCTIONS = config.RAW / "road_costs.parquet", config.RAW / "road_junctions.parquet"
FACTS = config.RAW / "build_facts.json"
SPOTS = config.RAW / "blackspots.json"


def average_speed(road_map, speed, pairs):
    """Average km/h over many trips, using the fastest route for each."""
    costs = road_map.costs(speed)
    totals = [road_map.totals(road_map.cheapest(a, b, costs["minutes"]), costs) for a, b in pairs]
    return sum(t["km"] for t in totals) / sum(t["minutes"] for t in totals) * 60


def usual_speed(road_map):
    """Scale the plan's 35 : 25 : 18 so the average trip matches TomTom's measured city average."""
    pairs, scale = random_trips(road_map, count=40), 0.7
    for _ in range(5):
        now = average_speed(road_map, {k: v * scale for k, v in config.START_SPEED.items()}, pairs)
        scale *= config.TOMTOM_AVERAGE / now
    return {k: round(v * scale, 1) for k, v in config.START_SPEED.items()}


def make(say=print):
    started = time.time()
    say("Roads: getting OpenStreetMap data (1 to 3 minutes the first time)")
    roads.download()
    places.download()
    junctions, edges = roads.build()
    say(f"Roads: {len(edges):,} segments, {len(junctions):,} junctions")

    say("Crashes: getting police reports")
    crashes.download()
    mapped, share = crashes.prepare(crashes.load())
    edges["crash_risk"], details = crashes.risk(edges, mapped, share)
    say(f"Crashes: {details['crashes_used']:,} injury crashes placed on roads")

    road_map = RoadMap(junctions, edges)
    speeds = {"quiet": config.QUIET_SPEED, "usual": usual_speed(road_map),
              "jammed": {k: config.TOMTOM_RUSH for k in config.START_SPEED}}
    say(f"Speeds: usual traffic is {speeds['usual']} km/h")

    junctions.to_parquet(JUNCTIONS)
    edges.to_parquet(ROADS)
    FACTS.write_text(json.dumps({"speeds": speeds, "crash_model": details,
                                 "roads_date": time.strftime("%d %b %Y", time.localtime(roads.RAW_FILE.stat().st_mtime))}))
    say(f"Built in {time.time() - started:.0f} seconds")


def find_spots():
    """Done here, once, so the running services never need the police reports themselves."""
    mapped, _ = crashes.prepare(crashes.load())
    SPOTS.write_text(json.dumps(blackspots.find(gpd.read_parquet(ROADS), mapped)))


def load():
    """-> (road map, speeds for each traffic state, facts about the build)"""
    facts = json.loads(FACTS.read_text())
    return RoadMap(pd.read_parquet(JUNCTIONS), gpd.read_parquet(ROADS)), facts["speeds"], facts


if __name__ == "__main__":
    if "--fresh" in sys.argv or not (ROADS.exists() and JUNCTIONS.exists() and FACTS.exists()):
        make()
        find_spots()
    elif not SPOTS.exists():
        find_spots()
    else:
        print("Map data is already built")
