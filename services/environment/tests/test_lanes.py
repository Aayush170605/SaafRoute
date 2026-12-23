"""The private roads of a campus, on the small made-up map: it lies between the road from A to D and junction B."""
import json

import numpy as np
import pytest
from shapely.geometry import LineString

from services.environment import build, costs, export_map, lanes, pack
from services.environment.roadmap import RoadMap

from .little_map import LAT, LON, STEP, little_roads
from .test_environment import SPEEDS

SPOTS = {"gate": (0, .5), "hall": (.4, .5), "lab": (.4, .2), "B": (1, 0), "in only": (.2, .5), "far": (3, 3), "farther": (3, 4), "A": (.02, .01), "shed": (.1, .1)}


def way(number, *nodes, **tags):
    return {"id": number, "nodes": list(nodes), "tags": tags,
            "geometry": [{"lon": LON + STEP * SPOTS[n][0], "lat": LAT + STEP * SPOTS[n][1]} for n in nodes]}


@pytest.fixture
def add(tmp_path, monkeypatch):
    """Gives the map with these lanes added. The road from A to D gets a point in the middle, where the gate is."""
    def make(*ways):
        monkeypatch.setattr(lanes, "FILE", tmp_path / "lanes.json")
        lanes.FILE.write_text(json.dumps(ways))
        junctions, edges = little_roads()
        for i in edges.index[(edges["u"] + edges["v"]).isin(["AD", "DA"])]:
            a, b = edges.geometry[i].coords
            edges.loc[[i], "geometry"] = [LineString([a, (LON, LAT + STEP / 2), b])]
        return junctions, edges, *lanes.add(junctions, edges)
    return make


CAMPUS = way(1, "gate", "hall", "lab"), way(2, "lab", "B")


def test_a_campus_is_added_and_the_public_map_stays_as_it_was(add):
    junctions, edges, more, all_roads = add(*CAMPUS)
    assert more["osmid"].tolist() == [*junctions["osmid"], *more["osmid"][len(junctions):]]
    public, private = all_roads[:len(edges)], all_roads[len(edges):]
    assert (public["lane"] == 0).all() and (private["lane"] == 1).all()                     # all of it is one campus
    assert public["length"].tolist() == edges["length"].tolist() and public.geometry.geom_equals(edges.geometry).all()
    links = set(zip(private["u"], private["v"]))
    assert {("lab", "B"), ("B", "lab"), ("gate", "lab"), ("lab", "gate")} <= links          # in and out, at a junction and at the gate
    # The gate is in the middle of a road, so the campus has its own copy of the way to both ends of it.
    copies = private[private["copy_of"] >= 0]
    assert set(zip(copies["u"], copies["v"])) == {("A", "gate"), ("gate", "D"), ("D", "gate"), ("gate", "A")}
    assert copies["length"].sum() == pytest.approx(2 * STEP * lanes.METRES_PER_DEGREE, rel=1e-3)


def test_a_lane_that_a_car_cannot_get_into_and_out_of_is_left_out(add):
    junctions, edges, more, all_roads = add(way(1, "gate", "in only", oneway="yes"), way(2, "far", "farther"))
    assert len(all_roads) == len(edges) and len(more) == len(junctions)
    _, edges, _, all_roads = add(way(1, "gate", "hall", "lab", oneway="yes"), way(2, "lab", "B", oneway="yes"))
    assert ("lab", "B") in set(zip(all_roads["u"], all_roads["v"])) and ("B", "lab") not in set(zip(all_roads["u"], all_roads["v"]))


def test_a_junction_that_somebody_has_moved_on_the_map_since_stays_where_ours_is(add):
    """The two downloads are from different days. With both positions in one map, a road could be shorter than a straight line."""
    junctions, _, _, all_roads = add(way(1, "A", "shed"))
    ours = junctions.set_index("osmid").loc["A"]
    [lane] = all_roads[(all_roads["u"] == "A") & (all_roads["v"] == "shed")].geometry
    assert lane.coords[0] == (ours["x"], ours["y"])


def test_a_closed_road_is_closed_at_the_gate_too(add):
    *_, junctions, edges = add(*CAMPUS)
    road_map = RoadMap(junctions, edges)
    data, order = export_map.make(road_map)
    facts, roads = pack.unpack(pack.MAP, data)
    from_a_to_d = int(np.flatnonzero((edges["u"] == "A") & (edges["v"] == "D") & (edges["lane"] == 0))[0])
    on_the_map = int(np.flatnonzero(order == from_a_to_d)[0])                               # roads have other numbers in the file
    _, cost = pack.unpack(pack.COSTS, costs.make(road_map, order, facts["map_id"], SPEEDS, {}, 1, [("1", "closed", [on_the_map])]))
    closed = edges.iloc[order[cost["closed"] == 1]]
    assert set(zip(closed["u"], closed["v"])) == {("A", "D"), ("A", "gate"), ("gate", "D")}  # not the other direction
    is_copy = roads["flags"] & export_map.COPY > 0
    assert is_copy.sum() == 4 and (roads["lane"][is_copy] == 1).all()


def test_the_old_searches_stay_on_public_roads(add):
    *_, junctions, edges = add(*CAMPUS)
    road_map = RoadMap(junctions, edges)
    a, b = (junctions["osmid"].tolist().index(n) for n in "AB")
    route = road_map.cheapest(a, b, road_map.costs(SPEEDS["usual"])["minutes"])
    assert (road_map.lane[route] == 0).all() and road_map.nearest(LAT + STEP * .2, LON + STEP * .4)[0] < len(little_roads()[0])


def test_a_map_without_lanes_is_built_again_when_they_can_be_had(tmp_path, monkeypatch):
    for name in ("ROADS", "JUNCTIONS", "FACTS"):
        monkeypatch.setattr(build, name, tmp_path / name)
    assert not build.is_built()
    for name, groups in (("ROADS", None), ("JUNCTIONS", None), ("FACTS", 12)):
        (tmp_path / name).write_text(json.dumps({"lanes": groups}))
    monkeypatch.setattr(lanes, "download", lambda: True)
    assert build.is_built()
    (tmp_path / "FACTS").write_text("{}")                       # built by an older version, or while OpenStreetMap was too busy
    assert not build.is_built()
    monkeypatch.setattr(lanes, "download", lambda: False)       # still too busy, so go on with the map that we have
    assert build.is_built()
