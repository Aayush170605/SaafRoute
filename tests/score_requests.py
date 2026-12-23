"""How well does the trip assistant understand people? Runs it on the labelled questions and counts (CP-26).

    .venv/bin/python tests/score_requests.py              the 10 questions for building
    .venv/bin/python tests/score_requests.py --hidden     the 40 hidden ones. Meant to be run once

Only the model's part is tested here: does it fill in the form correctly? Everything after that is ordinary code with ordinary tests.
"""
import datetime as dt
import hashlib
import json
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.agents import assistant, model  # noqa: E402
from services.environment import names, places  # noqa: E402

NOW = dt.datetime(2026, 12, 22, 7, 0, tzinfo=dt.timezone(dt.timedelta(hours=5, minutes=30)))       # early, so every time today is still ahead


# The questions were labelled before the app used its four tags. "safest" is understood too, but routes aren't sorted by it.
TAG = {"time": "fastest", "air": "cleanest", "noise": "quietest", "safety": "safest"}


def same_place(said, truth, known):
    if not said or not truth:
        return not said and not truth
    a, b = names.find_place(said, known), names.find_place(truth, known)
    return names.alike(said, truth) >= 85 or bool(a and b and a["name"] == b["name"])


def same_time(said, truth):
    said = assistant.departure(said, NOW)
    if not said or not truth:
        return not said and not truth
    day, clock = (1, truth[3:]) if truth.startswith("+1 ") else (0, truth)
    hour, minute = map(int, clock.split(":"))
    return dt.datetime.fromisoformat(said) == NOW.replace(hour=hour, minute=minute) + dt.timedelta(days=day)


def mark(ask, right, known):
    row = {"id": right["id"], "want": ask.want == right["want"]}
    if right["want"] in ("route", "explain"):                   # the rest of the form isn't used for the others
        row |= {"places": same_place(ask.start, right["start"], known) and same_place(ask.end, right["end"], known),
                "limit": (ask.limit_percent, ask.limit_minutes) == (right["limit_percent"], right["limit_minutes"]),
                "ranking": ask.ranking == [TAG.get(w, w) for w in right["ranking"]], "leave": same_time(ask.leave, right["leave"])}
    return row | {"all": all(v for k, v in row.items() if k != "id")}


def main():
    logging.disable(logging.WARNING)
    which = "hidden" if "--hidden" in sys.argv else "build"
    questions = [q for q in map(json.loads, (ROOT / "data" / "requests.jsonl").read_text().splitlines()) if q["set"] == which]
    asked, known = model.Model("assistant", stand_by=False), places.load()
    # A run that was cut off goes on where it stopped, but only if the form and its rules are still the same
    form = hashlib.sha256(f"{assistant.RULES}{assistant.Ask.model_json_schema()}".encode()).hexdigest()[:8]
    file = ROOT / "data" / "raw" / "scores" / f"requests_{which}_{asked.name.replace('/', '_').replace(':', '_')}_{form}.jsonl"
    file.parent.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(line) for line in file.read_text().splitlines()] if file.exists() else []
    if which == "build" and len(rows) == len(questions):
        rows = []                                               # a finished run may be repeated, but never the hidden one
    begun = {r["id"] for r in rows}
    with file.open("a" if rows else "w") as out:
        for q in questions:
            while q["id"] not in begun:
                try:
                    row = mark(assistant.understand(asked, q["text"], NOW), q, known)
                except model.Unusable:
                    row = {"id": q["id"], "want": False, "all": False}
                except model.Busy as busy:
                    if busy.seconds > 120:                      # the daily limit
                        sys.exit(f"The model is busy for {busy.seconds:.0f} more seconds. Run this again later, and it continues here.")
                    time.sleep(busy.seconds)
                    continue
                rows.append(row)
                begun.add(q["id"])
                print(json.dumps(row), file=out, flush=True)
    counts = {k: f"{sum(r[k] for r in rows if k in r)} of {sum(k in r for r in rows)}" for k in ("all", "want", "places", "limit", "ranking", "leave")}
    print(json.dumps({"model": asked.name, "date": f"{dt.date.today()}", "set": which, **counts}, indent=1))
    if which == "build":                                        # the mistakes. Not for the hidden ones, or we would learn from them
        print("\n".join(json.dumps(r) for r in rows if not r["all"]))


if __name__ == "__main__":
    main()
