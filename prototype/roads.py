"""Roads: download once, sort into three types, and save as a table."""
import geopandas as gpd
import numpy as np
import osmnx as ox
import pandas as pd
import shapely

from . import config

RAW_FILE = config.RAW / "roads_raw.graphml"
# The main server is often full, so try a mirror too. Both serve the same OpenStreetMap data.
SERVERS = ["https://overpass-api.de/api", "https://maps.mail.ru/osm/tools/overpass/api"]


def download():
    """Save the raw roads once, so results don't change when someone edits OpenStreetMap."""
    if RAW_FILE.exists():
        return
    config.RAW.mkdir(parents=True, exist_ok=True)
    ox.settings.use_cache = False
    ox.settings.overpass_rate_limit = False
    for server in reversed(SERVERS):
        ox.settings.overpass_url = server
        try:
            graph = ox.graph_from_bbox(config.BOX, network_type="drive", simplify=False,
                                       retain_all=True, truncate_by_edge=True)
            break
        except Exception as problem:   # any failure means "try the next server"
            print(f"  {server} didn't work ({type(problem).__name__})")
    else:
        raise SystemExit("Couldn't download the roads. The servers are busy: try again in a few minutes.")
    ox.save_graphml(graph, RAW_FILE)


def road_type(tag):
    return config.ROAD_TYPE.get(tag.removesuffix("_link"))


def beside_major(edges):
    """True for a smaller road that runs within 50 m of a major road for most of its length.

    Checks five points along each road, because one end near a junction isn't enough.
    """
    lines = edges.geometry.to_crs(config.METRES).to_numpy()
    is_major = (edges["road_type"] == "major").to_numpy()
    major = shapely.STRtree(lines[is_major])
    close = np.zeros(len(edges), dtype=int)
    for part in (0.1, 0.3, 0.5, 0.7, 0.9):
        points = shapely.line_interpolate_point(lines, part, normalized=True)
        near, _ = major.query_nearest(points, max_distance=config.BESIDE_METRES, all_matches=False)
        close[near] += 1
    return (close >= 3) & ~is_major


def build():
    """Raw download -> (junctions, edges). Each edge is one direction of one piece of road."""
    raw = ox.load_graphml(RAW_FILE)
    for _, point in raw.nodes(data=True):
        if "traffic_signals" in str(point.pop("highway", "")):
            point["signal"] = True

    # Keep only junctions, changes of road type, and signals. Drop the points at bends.
    graph = ox.simplify_graph(raw, node_attrs_include=["signal"], edge_attrs_differ=["highway"])
    graph.remove_edges_from([(u, v, k) for u, v, k, tag in graph.edges(keys=True, data="highway")
                             if road_type(tag) is None])
    # Keep the part where you can drive from anywhere to anywhere and back.
    graph = ox.truncate.largest_component(graph, strongly=True)

    nodes, table = ox.convert.graph_to_gdfs(graph)
    table = table.reset_index()
    edges = gpd.GeoDataFrame({
        "u": table["u"], "v": table["v"],
        "length": table["length"],
        "road_type": table["highway"].map(road_type),
        "highway": table["highway"],
        "name": table["name"].map(lambda n: n[0] if isinstance(n, list) else n).astype("string"),
        "oneway": table["oneway"].astype(bool),
        "ends_at_signal": table["v"].map(nodes["signal"].eq(True)),
    }, geometry=table.geometry, crs=4326)
    edges["beside_major"] = beside_major(edges)
    junctions = nodes[["y", "x", "geometry"]].reset_index()
    return junctions, edges
