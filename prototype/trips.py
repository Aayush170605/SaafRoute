"""The trips used to test the idea."""
import itertools

import numpy as np
import pandas as pd

from . import config

# The five places the plan names, at their OpenStreetMap positions (21 Dec 2026).
PLACES = {
    "Hebbal": (13.0382, 77.5919),
    "Yelahanka": (13.1007, 77.5963),
    "Jakkur": (13.0785, 77.6069),
    "Thanisandra": (13.0547, 77.6339),
    "Manyata Tech Park": (13.0484, 77.6207),
}


def metres_apart(a, b):
    lat = np.radians((a[0] + b[0]) / 2)
    return 111_195 * np.hypot(a[0] - b[0], (a[1] - b[1]) * np.cos(lat))


def named_trips():
    return [(f"{a} to {b}", PLACES[a], PLACES[b]) for a, b in itertools.permutations(PLACES, 2)
            if metres_apart(PLACES[a], PLACES[b]) >= 3000]


def first_trips():
    table = pd.read_csv(config.ROOT / "data" / "test_trips.csv")
    return [(t["name"].replace("_", " "), (t["start_lat"], t["start_lon"]), (t["end_lat"], t["end_lon"]))
            for _, t in table.iterrows()]


def random_trips(road_map, count=100, seed=42):
    """Pairs of random junctions 3 to 12 km apart, away from the edge of the map."""
    rng = np.random.default_rng(seed)
    x, y = road_map.points.T
    inner = np.flatnonzero((x > x.min() + 1000) & (x < x.max() - 1000) & (y > y.min() + 1000) & (y < y.max() - 1000))
    pairs = []
    while len(pairs) < count:
        a, b = rng.choice(inner, 2)
        if 3000 < np.hypot(x[a] - x[b], y[a] - y[b]) < 12000:
            pairs.append((int(a), int(b)))
    return pairs
