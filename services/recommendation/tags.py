"""The four things a person can care about, and how their own order sorts the routes (docs/decisions.md, D36).

The search (Go) finds up to four routes and puts each of these tags on exactly one of them. It knows nothing about people.
"""
TAGS = ("fastest", "shortest", "quietest", "cleanest")
USUAL_ORDER = TAGS              # for someone who hasn't told us anything yet
USUAL_LIMIT = 0.20              # most extra time compared with the fastest route: 0.20 is 20% longer


def in_order(routes, ranking):
    """`routes` holds the tags of each route. -> their positions, best first: the route with the tag this person put first
    is the recommended one, then comes the route with their second tag, and so on."""
    if sorted(ranking) != sorted(TAGS):
        raise ValueError("The ranking must have each tag once.")
    # A route without tags goes last. That only happens for a moment, when routing is still the older version.
    return sorted(range(len(routes)), key=lambda i: min(map(ranking.index, routes[i]), default=len(TAGS)))
