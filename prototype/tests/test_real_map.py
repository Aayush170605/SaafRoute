"""Tests on the real map. Skipped until it has been built."""
import networkx as nx
import numpy as np
import pytest

from prototype.routes import options
from services.environment import build
from services.environment.roadmap import random_trips

pytestmark = pytest.mark.skipif(not build.FACTS.exists(), reason="run ./start.sh once first")


@pytest.fixture(scope="module")
def real():
    road_map, speeds, _ = build.load()
    return road_map, road_map.costs(speeds["usual"])


def test_routes_match_a_separate_library(real):
    """Same cost as NetworkX's Dijkstra on 100 random trips, on random mixes of the costs. Both use public roads only."""
    road_map, costs = real
    rng = np.random.default_rng(7)
    mix = sum(w * costs[f] / costs[f].mean() for f, w in zip(("minutes", "soot", "crashes"), rng.random(3)))
    graph = nx.MultiDiGraph()
    public = road_map.lane == 0
    graph.add_weighted_edges_from(zip(road_map.start[public].tolist(), road_map.end[public].tolist(), mix[public].tolist()))
    for a, b in random_trips(road_map, count=100, seed=1):
        ours = mix[road_map.cheapest(a, b, mix)].sum()
        assert ours == pytest.approx(nx.bidirectional_dijkstra(graph, a, b)[0], rel=1e-9)


def test_every_route_is_connected_and_ends_in_the_right_place(real):
    road_map, costs = real
    for a, b in random_trips(road_map, count=10, seed=2):
        found = options(road_map, a, b, costs)
        for route in found:
            assert road_map.start[route.edges[0]] == a and road_map.end[route.edges[-1]] == b
            assert (road_map.end[route.edges[:-1]] == road_map.start[route.edges[1:]]).all()
            assert route.totals["minutes"] >= found[0].totals["minutes"] - 1e-9


def test_every_road_has_every_cost(real):
    road_map, costs = real
    for name, values in costs.items():
        assert np.isfinite(values).all() and (values >= 0).all(), name
    # The police only write down crashes on public roads. A lane that is a copy of a piece of public road has its crashes too
    public = (road_map.lane == 0) | (road_map.edges["copy_of"] >= 0)
    assert (costs["minutes"] > 0).all() and (costs["crashes"][public] > 0).all() and (costs["crashes"][~public] == 0).all()
