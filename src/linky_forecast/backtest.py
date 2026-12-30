"""Backtest: replay the production schedule on past data, against three simple references.

Every forecast only sees the hours before its issue time. All methods are scored on the same
(issue time, hour) pairs.
"""

from datetime import timedelta

import numpy as np
import pandas as pd

from .model import HORIZON_HOURS, forecast, train
from .series import HISTORY, HOUR, model_window

STEP = timedelta(hours=6)
DAY = timedelta(days=1)
WEEK = timedelta(days=7)


def read_csv(path: str) -> pd.Series:
    """Hourly consumption from a file with the columns `hour` (with time zone) and `consumption_kwh`.

    Hours that were not measured must be absent, as must those that carry the energy of an outage.
    """
    table = pd.read_csv(path)
    index = pd.DatetimeIndex(pd.to_datetime(table["hour"], utc=True))
    return pd.Series(table["consumption_kwh"].to_numpy(float), index=index).sort_index()


def references(load: pd.Series, as_of: pd.Timestamp) -> dict[str, pd.Series]:
    """Forecasts that need no model."""
    hours = pd.date_range(as_of, periods=HORIZON_HOURS, freq="h")
    past = load[load.index < as_of]
    window = past[past.index >= as_of - HISTORY]
    profile = window.groupby(window.index.hour).mean()
    days_back = (hours - as_of).days + 1
    return {
        "same hour, previous day": pd.Series(past.reindex(hours - days_back * DAY).to_numpy(), hours),
        "same hour, previous week": pd.Series(past.reindex(hours - WEEK).to_numpy(), hours),
        "mean of the hour over 21 days": pd.Series(profile.reindex(hours.hour).to_numpy(), hours),
    }


def run(load: pd.Series, first: pd.Timestamp, last: pd.Timestamp) -> tuple[pd.DataFrame, int]:
    """Forecast every six hours from `first` to `last`, retraining on Sundays at 00:00 UTC.

    Returns one row of errors per method, and the number of issue times.
    """
    if first > last:
        raise ValueError(
            "no forecast to replay: a backtest needs 21 days of history then 72 hours to forecast, "
            f"24 days in all; the consumption covers {load.index[0]:%Y-%m-%d %H:%M} "
            f"to {load.index[-1]:%Y-%m-%d %H:%M} UTC"
        )
    issue_times = pd.date_range(first, last, freq=STEP)
    forecasts = []
    model = None
    for as_of in issue_times:
        window = model_window(load, as_of)
        if model is None or (as_of.day_of_week == 6 and as_of.hour == 0):
            model, _ = train(window)
        run_forecasts = {"SARIMA": forecast(window, model)}
        for name, values in references(load, as_of).items():
            run_forecasts[name] = pd.DataFrame({"predicted": values, "lower": np.nan, "upper": np.nan})
        for name, frame in run_forecasts.items():
            forecasts.append(frame.assign(method=name, as_of=as_of, observed=load.reindex(frame.index)))
    table = pd.concat(forecasts).rename_axis("hour").reset_index()
    return _errors(table), len(issue_times)


def _errors(table: pd.DataFrame) -> pd.DataFrame:
    usable = table.dropna(subset=["predicted", "observed"])
    pairs = usable.groupby(["as_of", "hour"])["method"].transform("nunique")
    common = usable[pairs == table["method"].nunique()]
    if common.empty:
        raise ValueError("no hour was both measured and forecast by every method")
    rows = {}
    for name, group in common.groupby("method", sort=False):
        error = group["predicted"] - group["observed"]
        inside = group["observed"].between(group["lower"], group["upper"])
        rows[name] = {
            "pairs": len(group),
            "mae_kwh": error.abs().mean(),
            "rmse_kwh": (error**2).mean() ** 0.5,
            "bias_kwh": error.mean(),
            "coverage_80": inside.mean() if group["lower"].notna().all() else np.nan,
        }
    return pd.DataFrame(rows).T


def default_range(load: pd.Series) -> tuple[pd.Timestamp, pd.Timestamp]:
    """All the issue times with 21 days behind them and 72 hours ahead."""
    if load.empty:
        raise ValueError("there is no consumption to replay")
    first = (load.index[0] + HISTORY).ceil("6h")
    last = (load.index[-1] + HOUR - timedelta(hours=HORIZON_HOURS)).floor("6h")
    return first, last
