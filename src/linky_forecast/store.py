"""Forecast tables: write forecasts, score past ones, record drift checks."""

from datetime import datetime, timedelta

import pandas as pd
from scipy.stats import ks_2samp

from .model import HORIZON_HOURS
from .series import HISTORY, load_hourly


def create_forecast_table(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS gold.forecast (
               issued_at TIMESTAMPTZ NOT NULL, hour TIMESTAMPTZ NOT NULL,
               predicted_kwh DOUBLE PRECISION NOT NULL, lower_kwh DOUBLE PRECISION NOT NULL,
               upper_kwh DOUBLE PRECISION NOT NULL, model TEXT NOT NULL,
               PRIMARY KEY (issued_at, hour))"""
    )


def create_score_table(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS gold.forecast_score (
               issued_at TIMESTAMPTZ PRIMARY KEY, scored_at TIMESTAMPTZ NOT NULL,
               mae_kwh DOUBLE PRECISION NOT NULL, rmse_kwh DOUBLE PRECISION NOT NULL,
               coverage_80 DOUBLE PRECISION NOT NULL, scored_hours INT NOT NULL)"""
    )


def save_forecast(conn, issued_at: datetime, forecast: pd.DataFrame, model: str) -> None:
    """Replace the stored forecast of every hour the new one covers."""
    conn.execute("DELETE FROM gold.forecast WHERE hour = ANY(%s)", (list(forecast.index),))
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO gold.forecast VALUES (%s, %s, %s, %s, %s, %s)",
            [(issued_at, r.Index, r.predicted, r.lower, r.upper, model) for r in forecast.itertuples()],
        )


def score(forecast: pd.DataFrame, observed: pd.Series) -> dict[str, float] | None:
    """Errors in kWh and share of hours inside the interval, over the observed hours."""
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


def score_past_forecast(conn, as_of: datetime) -> dict[str, float] | None:
    """Score the latest forecast whose 72 hours have elapsed."""
    horizon = timedelta(hours=HORIZON_HOURS)
    row = conn.execute(
        "SELECT max(issued_at) FROM gold.forecast WHERE issued_at <= %s", (as_of - horizon,)
    ).fetchone()
    if row[0] is None:
        return None
    issued_at = row[0]
    rows = conn.execute(
        "SELECT hour, predicted_kwh, lower_kwh, upper_kwh FROM gold.forecast WHERE issued_at = %s",
        (issued_at,),
    ).fetchall()
    stored = pd.DataFrame(rows, columns=["hour", "predicted", "lower", "upper"]).set_index("hour")
    stored.index = pd.DatetimeIndex(stored.index, tz="UTC")
    result = score(stored, load_hourly(conn, issued_at, issued_at + horizon))
    if result:
        conn.execute(
            """INSERT INTO gold.forecast_score VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (issued_at) DO NOTHING""",
            (issued_at, as_of, *result.values()),
        )
    return result


def check_drift(conn, window: pd.Series, as_of: datetime) -> bool | None:
    """Kolmogorov-Smirnov test: the last 21 days against the 21 days before them."""
    previous = load_hourly(conn, as_of - 2 * HISTORY, as_of - HISTORY)
    if previous.empty:
        return None
    test = ks_2samp(window, previous)
    drift = bool(test.pvalue < 0.05)
    conn.execute(
        "INSERT INTO gold.drift_check VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
        (as_of, float(test.statistic), float(test.pvalue), drift),
    )
    return drift
