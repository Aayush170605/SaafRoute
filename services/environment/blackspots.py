"""Places with many recent injury crashes, found from the police reports.

India's road ministry calls a stretch of about 500 m a black spot if it had 5 or more crashes with death or
serious injury in 3 years. We use the same distance, years and count on the crashes that have coordinates.
Some stations rarely record coordinates, so real black spots are certainly missing here.
"""
import numpy as np
from scipy.spatial import cKDTree

from prototype import crashes

WITHIN, AT_LEAST, SERIOUS = 250, 5, ["Fatal", "Grievous Injury"]


def find(edges, mapped, years=(2021, 2023)):
    recent = mapped[mapped["year"].between(*years) & mapped["severity"].isin(SERIOUS)]
    recent = crashes.snap(recent.reset_index(drop=True), edges)
    if recent.empty:
        return []
    where = np.column_stack([recent.geometry.x, recent.geometry.y])
    tree, free, spots = cKDTree(where), np.ones(len(where), dtype=bool), []
    while True:
        near = [[i for i in group if free[i]] for group in tree.query_ball_point(where, WITHIN)]
        best = max(range(len(near)), key=lambda i: len(near[i]) if free[i] else 0)
        if not free[best] or len(near[best]) < AT_LEAST:
            return spots
        group = recent.iloc[near[best]]
        names = edges["name"].iloc[group["index_right"]].dropna()
        spots.append({"road_name": names.mode().iloc[0] if len(names) else "", "crashes": len(group),
                      "deaths": int(group["severity"].eq("Fatal").sum()), "first_year": years[0], "last_year": years[1],
                      "lat": float(recent["lat"].iloc[best]), "lon": float(recent["lon"].iloc[best])})
        free[near[best]] = False                    # each crash counts for one spot only
