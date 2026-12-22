"""The Phase 1 go or no-go test. The rules were written down first: docs/decisions.md, D6.

    python -m prototype.gate
"""
import json
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from services.environment import build, config
from services.environment.roadmap import random_trips

from . import trips
from .routes import CLEAR_GAIN, compare, options

PASS_SHARE = 0.60
CHECKS = ("pm25", "fumes", "crashes", "noise")


def judge(road_map, name, start, end, costs):
    """Test one trip. Keeps the qualifying route that is better on the most things."""
    found = options(road_map, start, end, costs)
    others = [(r, compare(road_map, found[0], r)) for r in found[1:]]
    good = [(r, c) for r, c in others if c["qualifies"]]
    row = {"trip": name, "minutes": found[0].totals["minutes"], "km": found[0].totals["km"],
           "different": any(c["different"] for _, c in others), "qualifies": bool(good)}
    for factor in CHECKS:       # could *any* genuinely different route win on this factor?
        row[f"can_win_{factor}"] = any(factor in c["better"] for _, c in good)
    # Extra information, not part of the rule: a route that wins on something and loses on nothing.
    row["no_downside"] = any(all(c[f] < CLEAR_GAIN for f in CHECKS) for _, c in good)
    if good:
        route, best = min(good, key=lambda rc: (-len(rc[1]["better"]), rc[1]["extra_time"]))
        row.update(route=route.label, **{f: best[f] for f in ("extra_time", "shared", "beside", *CHECKS)})
    return row


def run_state(traffic):
    """Every trip in one traffic state. Loads its own map, so the states can run side by side."""
    road_map, speeds, _ = build.load()
    snap = lambda chosen: [(n, road_map.nearest(*a)[0], road_map.nearest(*b)[0]) for n, a, b in chosen]
    groups = {
        "named": snap(trips.named_trips()),
        "first five": snap(trips.first_trips()),
        "random": [(f"random {i + 1}", a, b) for i, (a, b) in enumerate(random_trips(road_map))],
    }
    costs = road_map.costs(speeds[traffic])
    return [{"traffic": traffic, "group": group, **judge(road_map, n, a, b, costs)}
            for group, chosen in groups.items() for n, a, b in chosen]


def run():
    """-> one table with every trip in every traffic state."""
    states = list(json.loads(build.FACTS.read_text())["speeds"])
    with ProcessPoolExecutor(len(states)) as workers:
        return pd.DataFrame([row for rows in workers.map(run_state, states) for row in rows])


def summary(table):
    columns = {"trip": "trips", "different": "different route", "qualifies": "qualifies",
               "no_downside": "no downside",
               **{f"can_win_{f}": f"can win on {f}" for f in CHECKS}}
    steps = {c: ("size" if c == "trip" else "mean") for c in columns}
    return table.groupby(["group", "traffic"], sort=False).agg(steps).rename(columns=columns)


if __name__ == "__main__":
    results = run()
    results.to_csv(config.RAW / "gate_results.csv", index=False)
    shares = results[results["group"] == "named"].groupby("traffic", sort=False)["qualifies"].mean()
    pd.set_option("display.width", 200, "display.max_columns", 30)
    print(summary(results).round(2).to_string())
    print("\nThe trips that decide it:")
    named = results[results["group"] == "named"].drop(columns=["group", "different", "no_downside", *[f"can_win_{f}" for f in CHECKS]])
    print(named.round(2).to_string(index=False))
    passed = bool((shares >= PASS_SHARE).all())
    print("\nQualifying share by traffic state:", {k: f"{v:.0%}" for k, v in shares.items()})
    print("GATE PASSED" if passed else "GATE NOT PASSED", f"(needs {PASS_SHARE:.0%} in every state)")
