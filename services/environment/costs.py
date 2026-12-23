"""Turn real data into costs for every road, as one numbered snapshot (CP-11).

The routing service knows no formulas. It adds up whatever numbers this file gives it.
"""
import datetime as dt

import numpy as np

from . import pack

INDIA = dt.timezone(dt.timedelta(hours=5, minutes=30))
QUIET, USUAL, JAMMED = "quiet", "usual", "jammed"

# Which traffic state to expect at each hour, India time. Start values: TomTom confirms a morning and an
# evening rush in Bengaluru, but the exact hours are our guess.
WEEKDAY = [QUIET] * 6 + [USUAL] * 2 + [JAMMED] * 3 + [USUAL] * 6 + [JAMMED] * 4 + [USUAL] + [QUIET] * 2
WEEKEND = [QUIET] * 8 + [USUAL] * 14 + [QUIET] * 2


def state_at(at):
    """The traffic to expect at a moment. The routing service follows the same table."""
    at = at.astimezone(INDIA)
    return (WEEKEND if at.weekday() >= 5 else WEEKDAY)[at.hour]


AVERAGE_PM25 = 30.0      # Hebbal's usual level (docs/NUMBERS.md), used only if there was never a reading


SLOWER = 2.0             # a slow road takes twice as long, and so you also breathe its air and hear its noise for twice as long (start value)


def make(road_map, order, map_id, speeds, air, version, problems=()):
    """-> file contents. `order` is the road order the map file uses. `problems` is what incidents.in_force gives."""
    closed, slower = np.zeros(len(order), dtype="u1"), np.ones(len(order), dtype="f4")
    for _, severity, roads in problems:
        if severity == "closed":
            closed[roads] = 1
        else:
            slower[roads] = SLOWER
    # A lane has its own copy of the public road at its gate (lanes.py). What happens on the road happens on the copy too.
    copy_of = road_map.edges["copy_of"].to_numpy()[order]
    copies, originals = np.flatnonzero(copy_of >= 0), np.argsort(order)[copy_of[copy_of >= 0]]
    closed[copies], slower[copies] = closed[originals], slower[originals]

    arrays = {"crashes": road_map.crashes[order].astype("f4")}
    pm25 = air.get("pm25") or AVERAGE_PM25
    for state, speed in speeds.items():
        costs = road_map.costs(speed)
        arrays[f"minutes_{state}"] = costs["minutes"][order].astype("f4")
        for name in ("pm_a", "pm_b"):           # micrograms per cubic metre x minutes
            arrays[f"{name}_{state}"] = (costs[name][order] * pm25).astype("f4")
        for name in ("soot", "ultrafine"):      # minutes, counted 1 on a residential road and more elsewhere
            arrays[f"{name}_{state}"] = costs[name][order].astype("f4")
        arrays[f"noisy_{state}"] = costs["noisy_minutes"][order].astype("f4")
        for name in ("minutes", "pm_a", "pm_b", "soot", "ultrafine", "noisy"):
            arrays[f"{name}_{state}"] *= slower
    arrays["closed"] = closed
    bad = [name for name, values in arrays.items() if not (np.isfinite(values).all() and (values >= 0).all())]
    if bad:
        raise ValueError(f"These costs have missing or negative values: {bad}")
    facts = {
        "map_id": map_id, "version": version,
        "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "pm25": pm25, "pm25_time": air.get("time") or "", "states": list(speeds), "problems": [p[0] for p in problems],
        "weekday": WEEKDAY, "weekend": WEEKEND,
        "sources": {
            "minutes": "OpenStreetMap lengths; speeds set to TomTom's city average",
            "pm_a": "OpenAQ Hebbal x CSTEP factor A", "pm_b": "OpenAQ Hebbal x CSTEP factor B",
            "soot": "CSTEP black carbon ratio", "ultrafine": "CSTEP ultrafine particle ratio",
            "crashes": "Karnataka State Police reports 2016 to 2023",
            "noisy": "Road type, from two published noise studies",
        },
    }
    return pack.pack(pack.COSTS, facts, arrays)
