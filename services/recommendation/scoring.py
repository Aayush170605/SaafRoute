"""Which route suits this person? (plan, section 3.6)

The search (Go) finds a few different routes and knows nothing about people. Scoring happens afterwards, on
finished routes, because satisfaction isn't something you can add up road by road: "10% longer" only means
something for a whole trip, and A* needs costs that add up.

Every total is first divided by the fastest route's total, so 0.89 means 11% less and 1.25 means 25% more.
"""
from dataclasses import dataclass

PRIORITIES = ("time", "air", "safety", "noise")
WEIGHTS = (0.52, 0.27, 0.15, 0.06)      # for the 1st, 2nd, 3rd and 4th priority
FULL = {"time": 1.05}                   # fully satisfied at this ratio or less
FULL_OTHERS = 0.70
NONE = 1.30                             # not satisfied at all at this ratio or more
CLOSE = 0.05                            # scores this near each other are "no clear difference" (start value)
DEFAULT_RANKING = ("time", "air", "safety", "noise")
DEFAULT_LIMIT = 0.30


@dataclass(frozen=True)
class Choice:
    route: int                  # position of the recommended route. 0 is the fastest
    clear: bool                 # False: another route is about as good for this person
    rival: int | None           # that other route
    scores: tuple               # one per route. None if the route is over the person's time limit


def ratio(value, fastest):
    """value / fastest. If the fastest route has none at all, having some counts as the worst."""
    if fastest > 0:
        return value / fastest
    return 1.0 if value <= 0 else NONE


def air_ratio(low, high, fastest_low, fastest_high):
    """PM2.5 with both published factors. If they disagree on which route is cleaner, we claim no difference."""
    a, b = ratio(low, fastest_low), ratio(high, fastest_high)
    if (a - 1) * (b - 1) <= 0:
        return 1.0
    return max(a, b) if a < 1 else min(a, b)        # the one closer to 1: only what both support


def satisfaction(priority, q):
    """1 is happy, 0 is unhappy, with a straight line between. This is the "fuzzy" part."""
    full = FULL.get(priority, FULL_OTHERS)
    return min(1.0, max(0.0, (NONE - q) / (NONE - full)))


def score(ranking, ratios):
    return sum(w * satisfaction(p, ratios[p]) for w, p in zip(WEIGHTS, ranking, strict=True))


def recommend(routes, ranking, limit):
    """`routes` holds one dict of ratios per route, the fastest first. -> Choice"""
    if sorted(ranking) != sorted(PRIORITIES):
        raise ValueError("The ranking must have each priority once.")
    # 1. Drop routes over the time limit. The fastest is always allowed.
    allowed = [i for i, r in enumerate(routes) if i == 0 or r["time"] <= 1 + limit + 1e-9]
    # 2. Score the rest.
    scores = {i: score(ranking, routes[i]) for i in allowed}
    top = max(scores.values())
    # 3. If others are about as good as the best, say so and take the quickest of them.
    near = sorted((i for i in allowed if top - scores[i] <= CLOSE + 1e-9), key=lambda i: (routes[i]["time"], i))
    return Choice(near[0], len(near) == 1, near[1] if len(near) > 1 else None,
                  tuple(round(scores[i], 3) if i in scores else None for i in range(len(routes))))
