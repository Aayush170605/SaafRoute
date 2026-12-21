"""Turns numbers into sentences and links. No sentence may state a number that isn't in the comparison."""
CLEAR = 0.05            # differences under 5% are not worth mentioning
WORDS = {"fumes": "exhaust fumes", "crashes": "recorded crashes", "noise": "time on noisy roads", "pm25": "PM2.5"}


def reason(change, extra_minutes):
    minutes = round(extra_minutes)
    text = "About the same time as the fastest" if minutes < 1 else f"{minutes} min longer than the fastest"
    better = [f"{-change[f]:.0%} {'fewer' if f == 'crashes' else 'less'} {word}" for f, word in WORDS.items() if change[f] <= -CLEAR]
    worse = [f"{change[f]:.0%} more {word}" for f, word in WORDS.items() if change[f] >= CLEAR]
    if better:
        text += ", with about " + (" and ".join([", ".join(better[:-1]), better[-1]]) if len(better) > 1 else better[0])
    return text + "." + (f" But {' and '.join(worse)}." if worse else "")


def suggest(changes):
    """Position of the route to suggest. 0 is the fastest, and changes[0] belongs to route 1.

    It must be a genuinely different route that is better on more things than it is worse on.
    Personal scoring replaces this in Phase 3.
    """
    def lead(change):
        return sum(change[f] <= -CLEAR for f in WORDS) - sum(change[f] >= CLEAR for f in WORDS)
    good = [i for i, change in enumerate(changes) if change["different"] and lead(change) > 0]
    return min(good, key=lambda i: (-lead(changes[i]), changes[i]["time"])) + 1 if good else 0


def google_link(start, end, stops):
    """Opens Google Maps. We only link to it: its routes are never drawn or stored here."""
    spot = lambda p: f"{p[0]:.6f},{p[1]:.6f}"
    link = f"https://www.google.com/maps/dir/?api=1&travelmode=driving&origin={spot(start)}&destination={spot(end)}"
    return link + ("&waypoints=" + "%7C".join(map(spot, stops)) if stops else "")
