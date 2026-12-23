"""What the agents can do. Nothing in this file can approve, delete or save anything.

Door    for the incident agent: look at roads and reports, and propose. It talks to the small door of the environment service
Public  for the trip assistant and the MCP server: the same public API that the web page uses, as a visitor who isn't signed in
"""
import httpx

from services.shared import telemetry


class Trouble(Exception):
    """The other service didn't answer, or said no. `known` means that the text is meant for the user."""
    def __init__(self, text, known=False):
        super().__init__(text)
        self.known = known


class Service:
    def __init__(self, address, patience=8):
        self.web = httpx.Client(base_url=address, timeout=patience)

    def ask(self, method, path, allowed=(200,), **more):
        try:
            with telemetry.step(f"{method} {path}", telemetry.SpanKind.CLIENT):
                reply = self.web.request(method, path, headers=telemetry.pass_on(), **more)
                answer = reply.json()
        except (httpx.HTTPError, ValueError) as problem:
            raise Trouble(type(problem).__name__) from None
        if reply.status_code not in allowed:
            text = answer.get("detail") if isinstance(answer, dict) else None
            raise Trouble(text if isinstance(text, str) else f"status {reply.status_code}", known=isinstance(text, str) and reply.status_code < 500)
        return answer

    def close(self):
        self.web.close()


class Door(Service):
    """The incident agent's tools"""
    def names_in(self, text):
        return self.ask("POST", "/names", json={"text": text})["mentioned"]

    def find_road(self, name, place=""):
        return self.ask("GET", "/roads", params={"q": name[:100], "near": place[:100]})

    def recent_reports(self, road, lat, lon):
        """What other people reported there in the last two hours, and nobody has decided about yet"""
        return [p for p in self.ask("GET", "/problems", params={"road": road, "lat": lat, "lon": lon}) if p["status"] == "waiting"]

    def propose_incident(self, proposal):
        """-> {"id", "status"}, or {"detail"} if a fixed check said no"""
        return self.ask("POST", "/proposals", allowed=(200, 409), json=proposal)


class Public(Service):
    """Read-only. Safe to give to any AI app, because every visitor of the web page can do the same."""
    def find_place(self, name):
        """The place people most likely mean -> {"name", "kind", "lat", "lon"} or None"""
        found = self.ask("GET", "/api/places", params={"q": name[:60]})
        same = [p for p in found if p["name"].lower() == name.strip().lower()]
        return (same or found or [None])[0]

    def plan_routes(self, start, end, ranking=None, limit=None, departure=None):
        """start, end: {"lat", "lon"}. ranking: all four tags. limit: 0.10 means at most 10% longer"""
        body = {"start": {k: start[k] for k in ("lat", "lon")}, "end": {k: end[k] for k in ("lat", "lon")}}
        if ranking:
            body["priorities"] = {"ranking": ranking, "limit": limit or 0.2}
        if departure:
            body["departure"] = departure
        return self.ask("POST", "/api/routes", json=body)

    def best_departure_time(self):
        return self.ask("GET", "/api/best-time")

    def list_incidents(self):
        return self.ask("GET", "/api/incidents")
