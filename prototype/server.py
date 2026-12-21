"""The map page and the small API behind it. Runs on this laptop only.

    python -m prototype.server
"""
import json
import os
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np

from . import air, build, config, places

PAGE = Path(__file__).parent / "page" / "index.html"
MAX_ROUTES, SAME_ROUTE = 5, 0.80        # plan, CP-09
WORDS = {"fumes": "exhaust fumes", "crashes": "recorded crashes", "noise": "time on noisy roads", "pm25": "PM2.5"}


def sentence(change, extra_minutes):
    """The reason, built only from the numbers in the comparison."""
    minutes = round(extra_minutes)
    time = "About the same time as the fastest" if minutes < 1 else f"{minutes} min longer than the fastest"
    better = [f"{-change[f]:.0%} {'fewer' if f == 'crashes' else 'less'} {word}"
              for f, word in WORDS.items() if f in change["better"]]
    worse = [f"{change[f]:.0%} more {word}" for f, word in WORDS.items() if change[f] >= config.CLEAR_GAIN]
    listed = " and ".join([", ".join(better[:-1]), better[-1]] if len(better) > 1 else better)
    return f"{time}, with about {listed}." + (f" But {' and '.join(worse)}." if worse else "")


def suggest(compared):
    """Which route to suggest: 0 is the fastest, 1 is the first alternative, and so on.

    An alternative must be genuinely different and better on more things than it is worse on.
    Real personal scoring comes in Phase 3.
    """
    def lead(change):
        return len(change["better"]) - sum(change[f] >= config.CLEAR_GAIN for f in WORDS)
    good = [i for i, change in enumerate(compared) if change["qualifies"] and lead(change) > 0]
    return min(good, key=lambda i: (-lead(compared[i]), compared[i]["extra_time"])) + 1 if good else 0


def google_link(start, end, stops):
    """Opens Google Maps with our stops. Google may pick other roads between them."""
    spot = lambda p: f"{p[1]:.6f},{p[0]:.6f}"
    link = f"https://www.google.com/maps/dir/?api=1&travelmode=driving&origin={spot(start)}&destination={spot(end)}"
    return link + ("&waypoints=" + "%7C".join(map(spot, stops)) if stops else "")


class App:
    def __init__(self):
        self.map, self.speeds, self.facts = build.load()
        self.costs = {traffic: self.map.costs(speed) for traffic, speed in self.speeds.items()}
        self.places = places.load()
        self.hotspots = self.find_hotspots()

    def find_hotspots(self, share=0.02):
        """The 2% of road length with the most recorded crashes per km."""
        per_km = self.map.crashes / self.map.metres
        order = np.argsort(-per_km)
        order = order[np.cumsum(self.map.metres[order]) <= share * self.map.metres.sum()]
        return {"type": "MultiLineString",
                "coordinates": [[[round(x, 5), round(y, 5)] for x, y in self.map.lines[i].coords] for i in order]}

    def line(self, route):
        points = []
        for i in route.edges:
            points += [[round(x, 6), round(y, 6)] for x, y in self.map.lines[i].coords][1 if points else 0:]
        return points

    def stops(self, route):
        """Up to three points that keep Google on our route: about 1/4, 1/2 and 3/4 of the way.

        Each is the middle of an ordinary two-way road. On a highway or a one-way service road, Google can
        put the stop on the wrong side and add a long detour. We skip a stop if no safe road is close.
        """
        metres = self.map.metres[route.edges]
        middle = np.cumsum(metres) - metres / 2
        roads = self.map.edges.iloc[route.edges]
        safe = (~roads["oneway"] & (roads["road_type"] != "major") & ~roads["beside_major"]).to_numpy() & (metres >= 40)
        chosen = []
        for part in (0.25, 0.5, 0.75):
            gap = np.where(safe, np.abs(middle - part * metres.sum()), np.inf)
            best = int(np.argmin(gap))
            if gap[best] <= 0.12 * metres.sum() and best not in chosen:
                chosen.append(best)
        points = [self.map.lines[route.edges[i]].interpolate(0.5, normalized=True) for i in chosen]
        return [(p.x, p.y) for p in points]

    def info(self):
        return {"air": air.current(), "speeds": self.speeds, "roads_date": self.facts["roads_date"],
                "crashes_used": self.facts["crash_model"]["crashes_used"]}

    def routes(self, start, end, traffic):
        (a, gap_a), (b, gap_b) = self.map.nearest(*start), self.map.nearest(*end)
        if a == b:
            return {"error": "The start and end are at the same junction. Pick places further apart."}
        found = self.map.options(a, b, self.costs[traffic])
        if not found:
            return {"error": "There is no driving route between these places on our map."}
        fastest, kept, compared = found[0], [found[0]], []
        for route in found[1:]:
            change = self.map.compare(fastest, route)
            if change["extra_time"] >= config.MAX_EXTRA_TIME or not change["better"]:
                continue
            if any(self.map.shared(k.edges, route.edges) > SAME_ROUTE for k in kept):
                continue
            kept.append(route)
            compared.append(change)
        kept, compared = kept[:MAX_ROUTES], compared[:MAX_ROUTES - 1]
        pick = suggest(compared)
        result = []
        for i, route in enumerate(kept):
            points = self.line(route)
            same_name = sum(k.label == route.label for k in kept[:i])       # the same lean can win twice
            label = f"{route.label}, option {same_name + 1}" if same_name else route.label
            row = {"label": label, "minutes": round(route.totals["minutes"], 1),
                   "km": round(route.totals["km"], 1), "line": points, "google": google_link(points[0], points[-1], self.stops(route))}
            if i:
                change = compared[i - 1]
                row["reason"] = sentence(change, route.totals["minutes"] - fastest.totals["minutes"])
                row["change"] = {k: round(change[k], 3) for k in ("extra_time", "shared", *WORDS)}
                row["beside_fastest"] = not change["different"]
            result.append(row)
        return {"routes": result, "suggested": pick, "metres_to_road": [round(gap_a), round(gap_b)]}


def read_point(text):
    lat, lon = (float(x) for x in text.split(","))
    west, south, east, north = config.BOX
    if not (south <= lat <= north and west <= lon <= east):
        raise ValueError("Pick places inside the map area, Hebbal to Yelahanka.")
    return lat, lon


def handler(app):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if url.path == "/":
                    return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
                if url.path == "/api/info":
                    return self.send_json(app.info())
                if url.path == "/api/places":
                    return self.send_json(app.places)
                if url.path == "/api/hotspots":
                    return self.send_json(app.hotspots)
                if url.path == "/api/routes":
                    traffic = query.get("traffic", "usual")
                    if traffic not in app.costs:
                        raise ValueError(f"traffic must be one of {', '.join(app.costs)}")
                    return self.send_json(app.routes(read_point(query["from"]), read_point(query["to"]), traffic))
                self.send_json({"error": "Not found"}, 404)
            except KeyError as missing:
                self.send_json({"error": f"Missing {missing}"}, 400)
            except ValueError as problem:
                self.send_json({"error": str(problem)}, 400)

        def send_json(self, value, status=200):
            self.send(status, json.dumps(value).encode(), "application/json")

        def send(self, status, body, kind):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass        # keep the terminal quiet

    return Handler


def main():
    app = App()
    wanted = int(os.environ.get("PORT", 8000))
    for port in range(wanted, wanted + 20):         # use the next free port if this one is taken
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), handler(app))
            break
        except OSError:
            continue
    else:
        raise SystemExit("No free port found")
    address = f"http://localhost:{port}"
    print(f"\nSaafRoute is running at {address}\nPress Control+C to stop.", flush=True)
    if not os.environ.get("NO_BROWSER"):
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
