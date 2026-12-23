"""Pack the road map into one file for the routing service (CP-07).

    python -m services.environment.export_map
"""
import hashlib

import numpy as np
import shapely

from . import build, config, pack
from .names import spoken

FILE = config.RAW / "roadmap.bin"
KINDS = {"major": 0, "arterial": 1, "residential": 2}
SIGNAL, ONEWAY, BESIDE_MAJOR, COPY = 1, 2, 4, 8     # bits in the "flags" array


def degrees(values):
    """Whole millionths of a degree: about 11 cm, and half the size of a float64."""
    return np.round(np.asarray(values) * 1e6).astype("i4")


def make(road_map):
    """-> (file contents, the order that road segments were put in)

    Segments are sorted by where they start. All roads leaving one junction then sit side by side, and
    the search can read them in one sweep.
    """
    edges = road_map.edges
    order = np.lexsort((road_map.end, road_map.start))
    edges = edges.iloc[order]
    start, end = road_map.start[order], road_map.end[order]

    points = shapely.get_coordinates(edges.geometry.to_numpy())
    line_start = np.concatenate([[0], np.cumsum(shapely.get_num_coordinates(edges.geometry.to_numpy()))])
    junctions = np.zeros((road_map.size, 2))
    junctions[start] = points[line_start[:-1]]          # every junction starts at least one road
    names, name_number = np.unique(edges["name"].fillna("").map(spoken).to_numpy(dtype=str), return_inverse=True)     # for "via Bellary Road"

    arrays = {
        "junction_lat": degrees(junctions[:, 1]), "junction_lon": degrees(junctions[:, 0]),
        "first_road": np.searchsorted(start, np.arange(road_map.size + 1)).astype("i4"),
        "to": end.astype("i4"),
        "metres": edges["length"].to_numpy().astype("f4"),
        "kind": edges["road_type"].map(KINDS).to_numpy().astype("u1"),
        "flags": (edges["ends_at_signal"] * SIGNAL + edges["oneway"] * ONEWAY
                  + edges["beside_major"] * BESIDE_MAJOR + edges["copy_of"].ge(0) * COPY).to_numpy().astype("u1"),
        "lane": edges["lane"].to_numpy().astype("i4"),
        "name": name_number.astype("i4"),
        "line_start": line_start.astype("i4"),
        "line_lat": degrees(points[:, 1]), "line_lon": degrees(points[:, 0]),
    }
    # The id changes whenever the roads change, so costs for an old map are never used on a new one.
    map_id = hashlib.sha256(b"".join(a.tobytes() for a in arrays.values())).hexdigest()[:12]
    return pack.pack(pack.MAP, {"map_id": map_id, "names": names.tolist()}, arrays), order


def main():
    road_map, _, _ = build.load()
    data, _ = make(road_map)
    FILE.write_bytes(data)
    print(f"Road map: {road_map.size:,} junctions, {len(road_map.edges):,} segments, {len(data) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
