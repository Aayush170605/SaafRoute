"""Answers about trips, for the trip assistant and the MCP server. Every number comes from the public API, never from a model."""
import datetime as dt

INDIA = dt.timezone(dt.timedelta(hours=5, minutes=30))
WISHES = {"fastest": "the fastest", "shortest": "the shortest", "quietest": "the quietest", "cleanest": "the cleanest air"}
PROBLEMS = {"closed": "road closed", "flooded": "flooded", "roadwork": "road work", "crash": "crash", "slow": "very slow"}
USUAL_LIMIT, LEAST, MOST = 0.20, 0.05, 0.50             # the same as in services/recommendation
ESTIMATED = "Times are not live traffic, and air, crashes and noise on each road are estimates."


class Unclear(Exception):
    """Something is missing. The text is a question or a hint for the user."""


def full_ranking(wanted):
    """What they asked for comes first, then the rest in the usual order."""
    first = list(dict.fromkeys(wanted))
    return first + [w for w in WISHES if w not in first]


def find_place(public, name, which):
    if not name.strip():
        raise Unclear(f"Where does the trip {which}?")
    found = public.find_place(name)
    if found is None:
        raise Unclear(f"We don't know \u201c{name[:60]}\u201d. Try an area or a landmark between Hebbal and Yelahanka.")
    return found


def plan(public, start, end, ranking, limit_percent=None, limit_minutes=None, departure=None, usual=None):
    """-> {"start", "end", "ranking", "limit", "answer"}. usual: the person's own answers, for what they didn't mention."""
    start, end = find_place(public, start, "start"), find_place(public, end, "end")
    usual = usual or {"ranking": list(WISHES), "limit": USUAL_LIMIT}
    order = full_ranking([*ranking, *usual["ranking"]])
    limit = limit_percent / 100 if limit_percent is not None else usual["limit"]
    if limit_minutes is not None:                       # how much that is depends on the fastest route, so ask for that first
        limit = limit_minutes / max(fastest(public.plan_routes(start, end, order, MOST, departure))["minutes"], 1)
    limit = round(min(max(limit, LEAST), MOST), 2)
    return {"start": start, "end": end, "ranking": order, "limit": limit, "answer": public.plan_routes(start, end, order, limit, departure)}


def fastest(answer):
    return next(r for r in answer["routes"] if "fastest" in r["tags"])


# --- Sentences ---
def clock(time):
    at = dt.datetime.fromisoformat(time).astimezone(INDIA)
    return at.strftime("%I:%M %p").lstrip("0").replace(":00", "").lower()


def day_and_clock(time, now):
    at = dt.datetime.fromisoformat(time).astimezone(INDIA)
    days = (at.date() - now.astimezone(INDIA).date()).days
    return clock(time) + ("" if days == 0 else " tomorrow" if days == 1 else f" on {at:%d %B}")


def size(route):
    """Quietest: 17 min, 9.0 km, via Kogilu Main Road."""
    return f"{route['label']}: {route['minutes']:.0f} min, {route['km']} km" + (f", via {route['via']}." if route.get("via") else ".")


def about_routes(answer):
    best = answer["routes"][0]
    return " ".join(filter(None, [size(best), best.get("reason"), answer["summary"]]))


def compare(answer):
    """Every route beside the fastest one"""
    quick = fastest(answer)
    lines = [size(quick)]
    lines += [f"{r['label']}: {r['reason']}" for r in answer["routes"] if r is not quick]
    return " ".join([*lines, answer["summary"], ESTIMATED])


def about_best_time(best, leave=None, now=None):
    hours = best["hours"]

    def less(row):
        share = round(-row["breathed"] * 100)
        return f"about {abs(share)}% {'less' if share > 0 else 'more'} PM2.5" if share else "about as much PM2.5"
    text = "Now is about as good a time to leave as any in the hours we can see." if best["best"] == 0 else \
        f"Around {day_and_clock(hours[best['best']]['time'], now)} is best: {less(hours[best['best']])} than leaving now."
    if leave:
        at = dt.datetime.fromisoformat(leave).astimezone(INDIA)
        same = next((h for h in hours[1:] if dt.datetime.fromisoformat(h["time"]).astimezone(INDIA).replace(minute=0) == at.replace(minute=0, second=0, microsecond=0)), None)
        if same:
            text = f"Leaving around {day_and_clock(same['time'], now)} means {less(same)} than leaving now. " + text
    return f"{text} {best['based_on']}"


def about_problems(problems, now):
    if not problems:
        return "We know of no road problems between Hebbal and Yelahanka right now."
    lines = [f"{p['road_name']}: {PROBLEMS[p['kind']]}" + (", cars can still pass" if p["severity"] == "slow" and p["kind"] != "slow" else "")
             + (f", from {day_and_clock(p['starts_at'], now)}" if dt.datetime.fromisoformat(p["starts_at"]) > now else "") + f", until {day_and_clock(p['ends_at'], now)}." for p in problems[:10]]
    return " ".join(lines) + " Routes keep away from closed roads."
