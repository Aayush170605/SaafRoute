"""When is the air usually cleaner? Averages of Hebbal's own readings for each month and hour.

    python -m services.environment.usual_air      make usual_pm25.json again from the air archive

The archive comes from notebooks/02_air_data.ipynb. The result is small and is kept in Git, so nobody else has
to download the archive. The forecast (CP-27) is used first. These averages are for when there is none.
"""
import datetime as dt
import json
from pathlib import Path

from . import air, config, costs

FILE = Path(__file__).with_name("usual_pm25.json")
AHEAD = 12                      # hours to look ahead
FEWEST = 6                      # a forecast that covers fewer hours than this is too old to use
AWAKE = range(5, 23)            # don't suggest leaving in the middle of the night
WORTH_IT = 0.05                 # a smaller gain isn't worth waiting for, or waiting longer for


def make():
    import pandas as pd  # only needed here, not when the service runs
    table = pd.read_parquet(config.RAW / "cpcb_bengaluru.parquet")
    hebbal = table[table["station"].str.startswith("Hebbal")].set_index("time")["pm25"]
    hebbal.index = hebbal.index.tz_localize(None)       # labelled UTC, but really India time (docs/DATA.md)
    good = hebbal[hebbal.map(air.is_valid)]
    average = good.groupby([good.index.month, good.index.hour]).mean().round(1)
    months = ",\n  ".join(f'"{m}": {json.dumps(average[m].tolist())}' for m in range(1, 13))
    FILE.write_text(f"""{{
 "source": "CPCB readings at Hebbal, from github.com/Vonter/india-cpcb-aqi (ODbL)",
 "years": "{good.index.min():%B %Y} to {good.index.max():%B %Y}",
 "pm25_by_month_and_hour": {{
  {months}
 }}
}}
""")


def best_time(now, forecast=None):
    """Compare leaving now with leaving at the start of each of the next hours.

    What you breathe in depends on how dirty the air is and how long the trip takes, so we multiply the two.
    forecast: {hour: PM2.5} from forecast.py. If it doesn't cover this hour and a few more, the averages are used for all hours.
    Never both, because a jump between them would look like a change in the air.
    """
    usual = json.loads(FILE.read_text())
    now = now.astimezone(costs.INDIA)
    start = now.replace(minute=0, second=0, microsecond=0)
    ahead = {dt.datetime.fromisoformat(h): v for h, v in (forecast or {}).items()}
    reach = next((i for i in range(AHEAD + 1) if start + dt.timedelta(hours=i) not in ahead), AHEAD + 1)
    use = reach >= FEWEST
    rows = []
    for i in range(reach if use else AHEAD + 1):
        at = now if i == 0 else start + dt.timedelta(hours=i)
        state = costs.state_at(at)
        pm25 = ahead[start + dt.timedelta(hours=i)] if use else usual["pm25_by_month_and_hour"][str(at.month)][at.hour]
        rows.append({"time": at.isoformat(timespec="minutes"), "pm25": pm25, "traffic": state, "breathed": pm25 * config.TRIP_TIME[state]})
    for row in reversed(rows):                  # the first row last, because the others are compared with it
        row["breathed"] = round(row["breathed"] / rows[0]["breathed"] - 1, 3)
    allowed = [i for i, r in enumerate(rows) if i == 0 or dt.datetime.fromisoformat(r["time"]).hour in AWAKE]
    lowest = min(rows[i]["breathed"] for i in allowed)
    best = next(i for i in allowed if rows[i]["breathed"] <= lowest + WORTH_IT)     # the soonest that is about as good
    why = "A forecast of PM2.5 at Hebbal, made from the last readings and the weather. Traffic is what is usual at that hour." if use else \
        f"Average PM2.5 at Hebbal for this month and hour, {usual['years']}. Not a forecast."
    return {"hours": rows, "best": best, "based_on": why, "forecast": use}


if __name__ == "__main__":
    make()
