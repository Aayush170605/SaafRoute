"""The PM2.5 forecast (CP-27). The model itself is measured by ml/train_forecast.py."""
import datetime as dt

import numpy as np
import pandas as pd
import pytest
import requests

from services.environment import forecast, store, usual_air
from services.environment.costs import INDIA

from .test_api import full, web  # noqa: F401
from .test_database import db  # noqa: F401


@pytest.fixture
def table():
    """Every hour has its own number, so it is easy to see which hours were used."""
    hours = pd.date_range("2026-12-21 08:00", periods=31, freq="h")
    return pd.DataFrame({"pm25": np.arange(31.0) + 10, "city": 30.0, "temperature": 22.0, "humidity": 60.0, "wind": 2.0}, index=hours)


def test_the_model_only_sees_what_is_known_at_that_hour(table):
    row = forecast.inputs(table, 5).iloc[-1]                    # the last hour is 14:00, so this is a guess for 19:00
    assert (row["now"], row["ago_1"], row["ago_6"], row["hour"], row["month"]) == (40, 39, 34, 19, 12)
    assert row["same_hour_yesterday"] == table["pm25"]["2026-12-21 19:00"]
    changed = table.copy()
    changed.iloc[-1, :] = 999                                   # what comes later must not change an earlier row
    pd.testing.assert_frame_equal(forecast.inputs(table, 5).iloc[:-1], forecast.inputs(changed, 5).iloc[:-1])


def test_a_forecast_covers_the_next_twelve_hours(table):
    ahead = forecast.predict(table)
    assert list(ahead)[0] == "2026-12-22T14:00:00+05:30" and list(ahead)[-1] == "2026-12-23T02:00:00+05:30" and len(ahead) == 13
    assert ahead["2026-12-22T14:00:00+05:30"] == 40 and all(1 <= v <= 500 for v in ahead.values())
    table.iloc[3:6, 0], table["city"] = np.nan, np.nan          # missing readings are normal
    assert len(forecast.predict(table)) == 13


def test_no_forecast_is_not_a_problem(monkeypatch):
    monkeypatch.setattr(forecast.air, "key", lambda: "")
    assert forecast.make() is None
    monkeypatch.setattr(forecast.air, "key", lambda: "a key")
    monkeypatch.setattr(forecast, "live_table", lambda key: (_ for _ in ()).throw(requests.ConnectionError()))
    assert forecast.make() is None


NOON = dt.datetime(2026, 12, 22, 12, 20, tzinfo=INDIA)


def hours(first, values):
    return {(dt.datetime(2026, 12, 22, first, tzinfo=INDIA) + dt.timedelta(hours=i)).isoformat(): v for i, v in enumerate(values)}


def test_the_best_time_uses_a_fresh_forecast():
    best = usual_air.best_time(NOON, hours(10, [50, 50, 50, 50, 5, 50, 50, 50, 50, 50]))
    assert best["forecast"] and best["hours"][best["best"]]["time"] == "2026-12-22T14:00+05:30" and "forecast" in best["based_on"]
    assert len(best["hours"]) == 8                              # 12:00 to 19:00, as far as it reaches. Never mixed with the averages


@pytest.mark.parametrize("old", [None, {}, hours(0, [5] * 13), hours(8, [5] * 9)])
def test_an_old_forecast_is_not_used(old):
    best = usual_air.best_time(NOON, old)
    assert not best["forecast"] and "Not a forecast" in best["based_on"] and len(best["hours"]) == 13


def test_the_newest_forecast_is_kept_and_served(db, full):  # noqa: F811
    start = dt.datetime.now(INDIA).replace(minute=0, second=0, microsecond=0)
    for level in (90, 20):
        with full.app.state.db() as link:
            store.save_forecast(link, {(start + dt.timedelta(hours=i)).isoformat(): level for i in range(13)})
    got = full.get("/best-time").json()
    assert got["forecast"] and got["hours"][0]["pm25"] == 20
