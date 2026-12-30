"""What is watched after deployment: the error of past forecasts, and drift of consumption."""

from datetime import datetime, timedelta

import pandas as pd
from scipy.stats import ks_2samp

from .model import HORIZON_HOURS
from .series import HISTORY, load_hourly
from .store import read_forecast


def score(forecast: pd.DataFrame, observed: pd.Series) -> dict[str, float] | None:
    """Errors in kWh and share of hours inside the 80 % interval, over the observed hours."""
    joined = forecast.join(observed.rename("observed"), how="inner").dropna()
    if joined.empty:
        return None
    error = joined["predicted"] - joined["observed"]
    inside = joined["observed"].between(joined["lower"], joined["upper"])
    return {
        "mae_kwh": float(error.abs().mean()),
        "rmse_kwh": float((error**2).mean() ** 0.5),
        "coverage_80": float(inside.mean()),
        "scored_hours": len(joined),
    }


def score_elapsed_forecasts(conn, as_of: datetime) -> dict[datetime, dict[str, float]]:
    """Score every run whose 72 hours have elapsed and that has no score yet."""
    horizon = timedelta(hours=HORIZON_HOURS)
    pending = conn.execute(
        """SELECT DISTINCT issued_at FROM gold.forecast
           WHERE issued_at <= %s AND issued_at NOT IN (SELECT issued_at FROM gold.forecast_score)
           ORDER BY issued_at""",
        (as_of - horizon,),
    ).fetchall()
    scores = {}
    for (issued_at,) in pending:
        forecast = read_forecast(conn, issued_at)
        result = score(
            forecast, load_hourly(conn, forecast.index[0], forecast.index[-1] + timedelta(hours=1))
        )
        if result is None:
            continue
        conn.execute(
            """INSERT INTO gold.forecast_score
                   (issued_at, scored_at, mae_kwh, rmse_kwh, coverage_80, scored_hours)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (issued_at, as_of, *result.values()),
        )
        scores[issued_at] = result
    return scores


def check_drift(conn, as_of: datetime) -> bool | None:
    """Kolmogorov-Smirnov test: the last 21 days against the 21 days before them."""
    current = load_hourly(conn, as_of - HISTORY, as_of)
    previous = load_hourly(conn, as_of - 2 * HISTORY, as_of - HISTORY)
    if current.empty or previous.empty:
        return None
    test = ks_2samp(current, previous)
    drift = bool(test.pvalue < 0.05)
    conn.execute(
        "INSERT INTO gold.drift_check VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
        (as_of, float(test.statistic), float(test.pvalue), drift),
    )
    return drift
