"""Train the PM2.5 forecast for Hebbal and measure it against simple guesses (CP-27).

    .venv/bin/python ml/train_forecast.py

Reads data/raw/cpcb_bengaluru.parquet (from notebooks/02_air_data.ipynb) and past weather from Open-Meteo. Writes ml/model.json
and ml/metrics.json. The seed is fixed, so running it twice gives the same files.

The dates are never shuffled. We learn from 2024 to April 2026, choose the settings on May 2026, and look at June 2026 onwards
only once, at the end. A shuffled test would let the model see the hour before and after each test hour, which is cheating.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.environment import air, config, forecast  # noqa: E402

ARCHIVE, WEATHER = config.RAW / "cpcb_bengaluru.parquet", config.RAW / "weather.json"
VALIDATION, TEST = pd.Timestamp("2026-05-01"), pd.Timestamp("2026-06-01")
SEED, MOST_TREES, PATIENCE = 27, 1500, 50
SETTINGS = [{"max_depth": d, "eta": eta} for d in (4, 6, 8) for eta in (0.03, 0.1)]
FIXED = {"objective": "reg:absoluteerror", "tree_method": "hist", "subsample": 0.8, "colsample_bytree": 0.8, "min_child_weight": 20, "seed": SEED, "nthread": 4}


def load():
    """-> one row for every hour, India time"""
    table = pd.read_parquet(ARCHIVE)
    table["time"] = table["time"].dt.tz_localize(None)                  # labelled UTC, but really India time (docs/DATA.md)
    table.loc[~table["pm25"].map(air.is_valid), "pm25"] = np.nan
    wide = table.pivot_table(index="time", columns="station", values="pm25")
    hours = pd.DataFrame({"pm25": wide.filter(like="Hebbal").iloc[:, 0],
                          "city": wide[[c for c in wide if any(c.startswith(name) for name in forecast.CITY)]].mean(axis=1)})
    hours = hours.reindex(pd.date_range(hours.index.min(), hours.index.max(), freq="h"))
    if not WEATHER.exists():
        days = {"start_date": f"{hours.index.min():%Y-%m-%d}", "end_date": f"{hours.index.max():%Y-%m-%d}"}
        reply = requests.get("https://historical-forecast-api.open-meteo.com/v1/forecast", params={**forecast.OPEN_METEO, **days}, timeout=120)
        reply.raise_for_status()
        WEATHER.write_text(reply.text)
    return hours.join(forecast.weather_table(json.loads(WEATHER.read_text())))


def examples(hours):
    """-> (inputs, what really happened, the hour each row is about). One row for each hour and each number of hours ahead."""
    x = pd.concat([forecast.inputs(hours, h) for h in range(1, forecast.AHEAD + 1)])
    truth = np.concatenate([hours["pm25"].shift(-h).to_numpy() for h in range(1, forecast.AHEAD + 1)])
    about = x.index + pd.to_timedelta(x["ahead"].to_numpy(), unit="h")
    known = ~np.isnan(truth) & x["now"].notna().to_numpy()              # without a reading now there is nothing to start from
    return x[known], truth[known], about[known]


def data(x, truth):
    """The model learns the change from now. Learning the level itself was worse, because that differs a lot between seasons."""
    return xgb.DMatrix(x, label=truth - x["now"].to_numpy())


def usual(hours):
    """The table that the app used until now: the average for each month and hour. Made without the test months."""
    before = hours.loc[:TEST - pd.Timedelta(hours=1), "pm25"]
    return before.groupby([before.index.month, before.index.hour]).mean()


def main():
    hours = load()
    x, truth, about = examples(hours)
    made = x.index                                                      # when the guess is made. Both this and the hour it is about must be in the period
    learn, check, test = about < VALIDATION, (made >= VALIDATION) & (about < TEST), made >= TEST

    results = []
    for setting in SETTINGS:
        model = xgb.train({**FIXED, **setting}, data(x[learn], truth[learn]), MOST_TREES, evals=[(data(x[check], truth[check]), "may")],
                          early_stopping_rounds=PATIENCE, verbose_eval=False)
        results.append((model.best_score, setting, model.best_iteration + 1, model[:model.best_iteration + 1]))
        print(f"{setting}: {model.best_score:.3f} on May, {model.best_iteration + 1} trees")
    score, setting, trees, model = min(results, key=lambda r: r[0])

    # Is the model worth using this many hours ahead? Also decided on May. If not, the app says "same as now".
    may, _ = compare(model, hours, x[check], truth[check], about[check])
    better = [int(h) for h in may.index if may["XGBoost"][h] < may["same as now"][h]]

    before_test = about < TEST
    model = xgb.train({**FIXED, **setting}, data(x[before_test], truth[before_test]), trees)       # the same settings, now with May too
    miss, count = compare(model, hours, x[test], truth[test], about[test])
    model.save_model(forecast.MODEL)
    forecast.METRICS.write_text(json.dumps({
        "what": "Average error of PM2.5 at Hebbal, in micrograms per cubic metre", "learned_from": f"{hours.index.min():%Y-%m-%d} to 2026-05-31",
        "tested_on": f"2026-06-01 to {hours.index.max():%Y-%m-%d}", "test_guesses": count, "settings": setting, "trees": trees, "error_on_may": round(score, 2),
        "average_pm25_in_test": round(float(truth[test].mean()), 1), "error_by_hours_ahead": {int(h): row.round(2).to_dict() for h, row in miss.iterrows()},
        "use_model_for_hours_ahead": better}, indent=1) + "\n")
    print(miss.round(2).to_string())
    print("The app uses the model for these hours ahead:", better)


def compare(model, hours, x, truth, about):
    """-> (average error of every method for each number of hours ahead, how many guesses were compared)"""
    guess = pd.DataFrame({
        "XGBoost": np.clip(x["now"].to_numpy() + model.predict(xgb.DMatrix(x)), 1, 500),
        "same as now": x["now"].to_numpy(), "same hour yesterday": x["same_hour_yesterday"].to_numpy(),
        "usual for month and hour": usual(hours).reindex(list(zip(about.month, about.hour))).to_numpy()})
    fair = guess.notna().all(axis=1).to_numpy()                         # only hours where every method has an answer
    return guess[fair].sub(truth[fair], axis=0).abs().groupby(x["ahead"].to_numpy()[fair].astype(int)).mean(), int(fair.sum())


if __name__ == "__main__":
    main()
