"""Turns numbers into sentences and links. No sentence may state a number that isn't in the comparison."""
CLEAR = 0.05            # differences under 5% are not worth mentioning
WORDS = {"pm25": "PM2.5", "fumes": "exhaust fumes", "crashes": "recorded crashes", "noise": "time on noisy roads"}
MEASURED_BY = {"air": ("pm25", "fumes"), "safety": ("crashes",), "noise": ("noise",), "time": ()}
MAIN = {"air": "pm25", "safety": "crashes", "noise": "noise"}       # the number that scoring uses
CARE = {"time": "travel time", "air": "clean air", "safety": "crash risk", "noise": "noise"}


def reason(change, extra_minutes, ranking=("air", "safety", "noise", "time")):
    """How a route differs from the fastest one. What matters most to this person comes first."""
    order = [f for priority in ranking for f in MEASURED_BY[priority]]
    minutes = round(extra_minutes)
    text = "About the same time as the fastest" if minutes < 1 else f"{minutes} min longer than the fastest"
    better = [f"{-change[f]:.0%} {'fewer' if f == 'crashes' else 'less'} {WORDS[f]}" for f in order if change[f] <= -CLEAR]
    worse = [f"{change[f]:.0%} more {WORDS[f]}" for f in order if change[f] >= CLEAR]
    if better:
        text += ", with about " + (" and ".join([", ".join(better[:-1]), better[-1]]) if len(better) > 1 else better[0]) + " (estimated)"
    return text + "." + (f" But {' and '.join(worse)}." if worse else "")


def summary(labels, changes, choice, ranking, limit, personal=True):
    """One sentence that says why this route is recommended. `personal` is False if the person never set priorities."""
    if len(labels) == 1:
        return f"No other route within {'your' if personal else 'the'} {limit:.0%} limit is clearly better on anything."
    if not choice.clear:
        return (f"No clear difference between \u201c{labels[choice.route]}\u201d and \u201c{labels[choice.rival]}\u201d, "
                "so this is the quicker one.")
    if not personal:
        gains = [CARE[p] for p in ranking if p != "time" and choice.route and changes[choice.route][MAIN[p]] <= -CLEAR]
        return f"Only a little slower, and better on {' and '.join(gains[:2])}." if gains else "The others don't gain enough to make up for the extra time."
    if choice.route == 0:
        return "The fastest route suits you best, because you put a short time first." if ranking[0] == "time" else \
            f"The fastest route suits you best. The others don't gain enough on {CARE[ranking[0]]} to make up for the extra time."
    # Name the highest priority this route really improves. That isn't always the first one: with time first, a
    # route that takes a minute longer can still win on clean air.
    change = changes[choice.route]
    for place, priority in zip(("first", "second", "third", "last"), ranking):
        if priority != "time" and change[MAIN[priority]] <= -CLEAR:
            return f"Suits you best. It does better on {CARE[priority]}, which you ranked {place}."
    return "Suits you best when everything is counted together."


def google_link(start, end, stops):
    """Opens Google Maps. We only link to it: its routes are never drawn or stored here."""
    spot = lambda p: f"{p[0]:.6f},{p[1]:.6f}"
    link = f"https://www.google.com/maps/dir/?api=1&travelmode=driving&origin={spot(start)}&destination={spot(end)}"
    return link + ("&waypoints=" + "%7C".join(map(spot, stops)) if stops else "")
