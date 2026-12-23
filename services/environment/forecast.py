"""PM2.5 at Hebbal for the next 12 hours (CP-27).

ml/train_forecast.py trains the model with `inputs` below, and the running service uses the same function. So what the model
sees while working can't differ from what it learned. The weather is the weather now, not a weather forecast.
"""
import datetime as dt
import json
import logging

import numpy as np
import pandas as pd
import requests

from . import air, config, costs

log = logging.getLogger("environment")
MODEL, METRICS = config.ROOT / "ml" / "model.json", config.ROOT / "ml" / "metrics.json"
AHEAD = 12
CITY = {"Jayanagar": 12235267, "Bapuji Nagar": 12235240, "Silk Board": 12235285, "Hombegowda": 12235258}      # OpenAQ sensors of stations that report reliably
WEATHER = {"temperature": "temperature_2m", "humidity": "relative_humidity_2m", "wind": "wind_speed_10m"}
OPEN_METEO = {"latitude": 13.03, "longitude": 77.59, "hourly": ",".join(WEATHER.values()), "timezone": "Asia/Kolkata", "wind_speed_unit": "ms"}


def inputs(table, ahead):
    """One row for each hour in `table`: what we know at that hour, to guess the PM2.5 `ahead` hours later.

    table: one row for every hour, India time, no gaps. Columns pm25, city, temperature, humidity, wind. Missing values are fine.
    """
    pm, later = table["pm25"], table.index + pd.Timedelta(hours=ahead)
    x = pd.DataFrame({"ahead": ahead, "now": pm}, index=table.index)
    for hours in (1, 2, 3, 6):
        x[f"ago_{hours}"] = pm.shift(hours)
    x["day_mean"] = pm.rolling(24, min_periods=12).mean()
    x["same_hour_yesterday"] = pm.shift(24 - ahead)             # a day before the hour we guess. We already know it, because ahead < 24
    x["city"] = table["city"]
    x["hour"], x["month"] = later.hour, later.month
    for name in WEATHER:
        x[name] = table[name]
    return x.astype("float32")


# --- Live ---
def hours_of(sensor, key):
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    reply = requests.get(f"https://api.openaq.org/v3/sensors/{sensor}/hours", params={"datetime_from": since, "limit": 100}, headers={"X-API-Key": key}, timeout=15)
    reply.raise_for_status()
    return pd.Series({pd.Timestamp(r["period"]["datetimeFrom"]["local"][:19]): r["value"] for r in reply.json()["results"] if air.is_valid(r["value"])}, dtype="float64")


def live_table(key):
    """The last 30 hours, up to the newest hour that Hebbal has"""
    hebbal = hours_of(air.SENSOR, key)
    if hebbal.empty:
        raise ValueError("Hebbal has no readings")
    city = []
    for sensor in CITY.values():
        try:
            city.append(hours_of(sensor, key))
        except requests.RequestException:                       # the model can do without one
            pass
    weather = requests.get("https://api.open-meteo.com/v1/forecast", params={**OPEN_METEO, "past_days": 2, "forecast_days": 1}, timeout=15)
    weather.raise_for_status()
    table = pd.DataFrame({"pm25": hebbal}).reindex(pd.date_range(hebbal.index.max() - pd.Timedelta(hours=30), hebbal.index.max(), freq="h"))
    table["city"] = pd.concat(city, axis=1, sort=True).mean(axis=1).reindex(table.index) if city else np.nan
    return table.join(weather_table(weather.json()))


def weather_table(reply):
    rows = reply["hourly"]
    return pd.DataFrame({name: rows[theirs] for name, theirs in WEATHER.items()}, index=pd.to_datetime(rows["time"]))


def predict(table):
    """-> {hour: PM2.5}, from the newest reading to 12 hours later. For hours where the model was no better, it says "same as now"."""
    import xgboost as xgb  # only where a forecast is made
    model, use = xgb.Booster(model_file=MODEL), json.loads(METRICS.read_text())["use_model_for_hours_ahead"]
    newest, now = table.index[-1], float(table["pm25"].iloc[-1])
    change = model.predict(xgb.DMatrix(pd.concat([inputs(table, h).iloc[[-1]] for h in range(1, AHEAD + 1)])))
    guessed = [now] + [now + c if h in use else now for h, c in enumerate(change, 1)]
    return {(newest + pd.Timedelta(hours=h)).tz_localize(costs.INDIA).isoformat(): round(float(np.clip(v, 1, 500)), 1) for h, v in enumerate(guessed)}


def make():
    """-> a new forecast, or None. The app also works without one, so trouble here never stops anything."""
    key = air.key()
    if not key or not MODEL.exists():
        return None
    try:
        return predict(live_table(key))
    except (requests.RequestException, ValueError, KeyError) as problem:
        log.warning("no forecast: %s", type(problem).__name__)
        return None
