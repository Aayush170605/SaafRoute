"""Turns numbers into sentences and links. No sentence may state a number that isn't in the comparison."""
CLEAR = 0.05            # differences under 5% are not worth mentioning, because air and noise are estimates
MORE = {"fastest": "faster", "shortest": "shorter", "quietest": "quieter", "cleanest": "cleaner"}
MEASURED_BY = {"quietest": ("noise",), "cleanest": ("pm25", "fumes")}
WORDS = {"pm25": "PM2.5", "fumes": "exhaust fumes", "crashes": "recorded crashes", "noise": "time on noisy roads"}


def together(parts):
    """a, b and c"""
    return " and ".join(filter(None, [", ".join(parts[:-1]), parts[-1]])) if parts else ""


def label(tags):
    """A name for a route: Quietest and cleanest"""
    return together(list(tags)).capitalize() or "Route"


def reason(change, minutes, km, ranking):
    """How a route differs from the fastest one, as `change`, extra minutes and extra kilometres. Short enough to read at a
    glance: the two gains that matter most to this person, and everything that gets worse. The page can show all the numbers."""
    order = [f for tag in ranking for f in MEASURED_BY.get(tag, ())] + ["crashes"]
    minutes = round(minutes)
    text = "About the same time as the fastest" if minutes < 1 else f"{minutes} min longer than the fastest"
    if round(-km, 1) > 0:
        text += f" and {-km:.1f} km shorter"
    better = [f"{-change[f]:.0%} {'fewer' if f == 'crashes' else 'less'} {WORDS[f]}" for f in order if change[f] <= -CLEAR]
    worse = [f"{change[f]:.0%} more {WORDS[f]}" for f in order if change[f] >= CLEAR]
    if better:
        text += f", with about {together(better[:2])} (estimated)"
    return text + "." + (f" But {together(worse)}." if worse else "")


def summary(routes, ranking, limit):
    """Why the first route is first. `routes` holds the tags of each route, in the order that we show them."""
    wish = ranking[0]
    if len(routes) == 1:
        return f"No other route within {limit:.0%} extra time is clearly shorter, quieter or cleaner."
    if wish != "fastest" and "fastest" in routes[0]:
        return f"This is also the fastest route. No other one within {limit:.0%} extra time is clearly {MORE[wish]}."
    return "This is the fastest route." if wish == "fastest" else f"This is the {wish} route within {limit:.0%} extra time."


def google_link(start, end, stops):
    """Opens Google Maps with this trip. We only link to it: its routes are never drawn or stored here.

    A link can't carry a route, only points. The ends are the places the person chose. The stops are the fewest that keep Google on
    our route. It shows the whole trip first. With dir_action=navigate a phone began to guide at once, from wherever it was and only
    to the first stop, which looked like a wrong and much shorter trip (docs/decisions.md, D42)."""
    spot = lambda p: f"{p[0]:.6f},{p[1]:.6f}"
    link = f"https://www.google.com/maps/dir/?api=1&travelmode=driving&origin={spot(start)}&destination={spot(end)}"
    return link + ("&waypoints=" + "%7C".join(map(spot, stops)) if stops else "")


def expect(km, stops, is_fastest, into_closed=False):
    """What Google Maps will show, so that nobody has to wonder if it is the same trip. We opened our links by hand: Google was up to
    about a fifth longer, because it takes other roads near the stops (docs/NUMBERS.md). `into_closed`: no stop can keep it off a closed road."""
    if into_closed:
        return "Careful: a road on the usual way is closed, and Google Maps may not know that. Follow the line on our map there."
    if stops:
        which, them = ("one stop that keeps", "it") if stops == 1 else (f"{stops} stops that keep", "them")
        return f"Google Maps should show {km} to {km * 1.2:.1f} km, with {which} you near this route. Just drive past {them}."
    if is_fastest:
        return f"Our route is {km} km. Google Maps knows the traffic right now, so it may show another way."
    return "Google Maps may show another way. This route has no good place for a stop that would keep you on it."
