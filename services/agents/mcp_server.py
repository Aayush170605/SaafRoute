"""SaafRoute for AI apps, over MCP (CP-26). The app starts this program itself and talks to it through stdin and stdout.

    claude mcp add saafroute -e PYTHONPATH="$PWD" -- "$PWD/.venv/bin/python" -m services.agents.mcp_server

Four read-only tools. They use the same public API as the web page, as a visitor who isn't signed in. So an AI app can do nothing
here that a stranger with a browser can't. SaafRoute must be running. SAAFROUTE_URL says where, normally http://127.0.0.1:8000.
"""
import datetime as dt
import os
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from . import tools, trips

LOOK = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
server = MCPServer("saafroute", instructions="Driving routes in the north of Bengaluru, from Hebbal to Yelahanka: the fastest, the shortest, the quietest and the cleanest. "
                   "Times are not live traffic, and numbers for each road are estimates. Say so when you pass them on.", log_level="WARNING")
public = tools.Public(os.environ.get("SAAFROUTE_URL", "http://127.0.0.1:8000"), patience=10)

Start = Annotated[str, Field(description="Where the trip starts: an area or landmark, for example Jakkur", max_length=60)]
End = Annotated[str, Field(description="Where the trip ends, for example Manyata Tech Park", max_length=60)]
Wishes = Annotated[list[Literal[tuple(trips.WISHES)]], Field(description="What matters, most important first. May be empty")]
Limit = Annotated[int, Field(description="Most extra time compared with the fastest route, in percent", ge=5, le=50)]


def tried(work):
    """Tell the AI app what went wrong in a sentence, and never show an error from inside."""
    try:
        return work()
    except trips.Unclear as question:
        return {"problem": str(question)}
    except tools.Trouble as trouble:
        return {"problem": str(trouble) if trouble.known else "SaafRoute isn't answering. Is it running? Start it with ./start.sh"}


@server.tool(annotations=LOOK)
def plan_routes(start: Start, end: End, wishes: Wishes = [], max_extra_percent: Limit = 20) -> dict:  # noqa: B006, it is never changed
    """Find up to four driving routes, leaving now: the fastest, the shortest, the quietest and the cleanest. The one that suits the first wish comes first."""
    def work():
        made = trips.plan(public, start, end, wishes, max_extra_percent)
        got = made["answer"]
        return {"from": made["start"]["name"], "to": made["end"]["name"], "recommended": got["routes"][0]["label"], "why": got["summary"],
                "routes": [{k: r[k] for k in ("label", "minutes", "km", "via", "reason", "google") if r.get(k) is not None} for r in got["routes"]],
                "air_reading_is_old": got["data"]["old"], "note": trips.ESTIMATED}
    return tried(work)


@server.tool(annotations=LOOK)
def best_departure_time() -> dict:
    """When to leave in the next hours to breathe in the least PM2.5 on a drive."""
    return tried(lambda: {"answer": trips.about_best_time(public.best_departure_time(), now=dt.datetime.now(dt.timezone.utc))})


@server.tool(annotations=LOOK)
def list_incidents() -> dict:
    """Closed and slow roads that a reviewer or two people have confirmed."""
    def work():
        return {"incidents": [{k: p[k] for k in ("road_name", "kind", "severity", "starts_at", "ends_at")} for p in public.list_incidents()]}
    return tried(work)


@server.tool(annotations=LOOK)
def explain_route(start: Start, end: End, wishes: Wishes = [], max_extra_percent: Limit = 20) -> dict:  # noqa: B006
    """Compare every route of a trip with the fastest one: time, PM2.5, exhaust fumes, noise and recorded crashes."""
    def work():
        got = trips.plan(public, start, end, wishes, max_extra_percent)["answer"]
        return {"explanation": trips.compare(got),
                "differences_from_fastest": {r["label"]: {k: f"{v:+.0%}" for k, v in r["change"].items()} for r in got["routes"] if "change" in r}}
    return tried(work)


if __name__ == "__main__":
    server.run()
