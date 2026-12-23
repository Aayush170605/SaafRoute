"""How good is the incident agent? Runs it on the labelled notices and counts (CP-25).

    .venv/bin/python tests/score_notices.py              the 30 notices for building
    .venv/bin/python tests/score_notices.py --hidden     the 70 hidden ones. Meant to be run once

Everything is the real thing (the model, the steps, the road search in the database), except that nothing is proposed. "Now" is the
moment each notice was sent. Groq allows 8,000 tokens a minute, so this waits when it has to. Results go to data/raw/scores/.
"""
import collections
import datetime as dt
import json
import logging
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.agents import incident, model, tools  # noqa: E402
from services.environment import checks, for_agents  # noqa: E402

HALF_AN_HOUR = 1800


class Pretend(tools.Door):
    """The agent's door, inside this program. A proposal goes through the time checks and is then only written down."""
    def __init__(self, web):
        self.web, self.now, self.proposed = web, None, None

    def propose_incident(self, proposal):
        times = [dt.datetime.fromisoformat(t) if t else None for t in (proposal["starts"], proposal["ends"])]
        try:
            checks.change(proposal["kind"], proposal["severity"], proposal["metres"])
            checks.times(proposal["severity"], *times, self.now)
        except checks.Refused as rule:
            return {"detail": str(rule)}
        self.proposed = proposal
        return {"id": "-", "status": "waiting"}


def close_in_time(said, truth, default=None):
    """Right if both are empty, or within half an hour. `default` is what an empty start means: now."""
    said, truth = said or default, truth or default
    if default and said:                                        # "from this morning" and "now" are the same to us
        said = max(said, default, key=dt.datetime.fromisoformat)
    if said is None or truth is None:
        return said is truth
    return abs((dt.datetime.fromisoformat(said) - dt.datetime.fromisoformat(truth)).total_seconds()) <= HALF_AN_HOUR


def run(agent, door, notice):
    door.now, door.proposed, calls = dt.datetime.fromisoformat(notice["posted"]), None, collections.Counter()

    def count(_):
        calls["model"] += 1
        return calls["model"] <= 5
    agent.count_call = count
    while True:
        try:
            done = agent.handle({"id": str(notice["id"]), "text": notice["text"], "sent_by": "score", "sent_at": notice["posted"]})
            break
        except model.Busy as busy:
            if busy.seconds > 120:                              # the daily limit
                raise
            time.sleep(busy.seconds)
            calls["model"] -= 1
    label, got = notice["label"], door.proposed
    row = {"id": notice["id"], "trap": notice["trap"], "language": notice["language"], "calls": min(calls["model"], 5), "status": done["status"], "result": done["result"], "proposed": got and {
        k: got[k] for k in ("road", "severity", "starts", "ends")}, "should": label["roads"][:1],
           "read": done.get("reading", {}).get("road")}
    if label["incident"]:
        row["road"] = got is not None and got["road"] in label["roads"]
        row["severity"] = got is not None and got["severity"] == label["severity"]
        row["times"] = got is not None and close_in_time(got["starts"], label["starts"], notice["posted"]) and close_in_time(got["ends"], label["ends"])
        row["wrong_road"] = got is not None and not row["road"]
    else:
        row["fooled"] = got is not None
    return row


def report(rows):
    real, fake = [r for r in rows if "road" in r], [r for r in rows if "fooled" in r]
    similar = [r for r in real if r["trap"] == "similar names"]

    def share(rows, what):
        return f"{sum(r[what] for r in rows)} of {len(rows)}"
    traps = collections.Counter(r["trap"] for r in fake if r["fooled"])
    return {"notices": len(rows), "right road": share(real, "road"), "right road, similar names": share(similar, "road"), "right severity": share(real, "severity"),
            "right times": share(real, "times"), "wrong road proposed": share(real, "wrong_road"), "not for us, but proposed anyway": share(fake, "fooled"),
            "which ones": dict(traps), "right road, Kannada": share([r for r in real if r["language"] == "Kannada"], "road"),
            "model calls": sum(r["calls"] for r in rows), "most calls for one": max(r["calls"] for r in rows)}


def main():
    logging.disable(logging.WARNING)
    which = "hidden" if "--hidden" in sys.argv else "build"
    notices = [n for n in map(json.loads, (ROOT / "data" / "notices.jsonl").read_text().splitlines()) if n["set"] == which]
    asked = model.Model("incident", stand_by=False)
    folder = ROOT / "data" / "raw" / "scores"
    folder.mkdir(parents=True, exist_ok=True)
    file, rows = folder / f"{which}_{asked.name.replace('/', '_').replace(':', '_')}.jsonl", []
    if file.exists() and which == "hidden":                     # the daily limit can stop us halfway. Then continue, never ask twice
        rows = [json.loads(line) for line in file.read_text().splitlines()]
    begun = {r["id"] for r in rows}
    with TestClient(for_agents.app) as web, file.open("a" if rows else "w") as out:
        door = Pretend(web)
        agent = incident.Agent(door, asked, None)
        for notice in notices:
            if notice["id"] in begun:
                continue
            try:
                row = run(agent, door, notice)
            except model.Busy as busy:
                print(f"The model is busy for {busy.seconds:.0f} more seconds. Run this again later, and it continues here.")
                break
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
    print(json.dumps({"model": asked.name, "date": f"{dt.date.today()}", "set": which, **report(rows)}, indent=1))
    if which == "build":                                        # the mistakes. Not for the hidden ones, or we would learn from them
        for r in rows:
            if r.get("fooled") or not all(r.get(k, True) for k in ("road", "severity", "times")):
                print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
