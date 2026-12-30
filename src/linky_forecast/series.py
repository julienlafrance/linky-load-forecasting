"""Hourly consumption series: read it from PostgreSQL and prepare it for the model."""

from datetime import datetime, timedelta

import pandas as pd

HISTORY = timedelta(days=21)
HOUR = timedelta(hours=1)
OUTLIER_IQR_FACTOR = 3.0


def load_hourly(conn, since: datetime, until: datetime) -> pd.Series:
    """Consumption summed over the six tariffs, for the reliable hours in [since, until)."""
    rows = conn.execute(
        """SELECT hour, sum(consumption_kwh) FROM gold.hourly_consumption
           WHERE hour >= %s AND hour < %s GROUP BY hour HAVING bool_and(reliable) ORDER BY hour""",
        (since, until),
    ).fetchall()
    index = pd.DatetimeIndex([row[0] for row in rows], tz="UTC")
    return pd.Series([row[1] for row in rows], index=index, name="consumption_kwh", dtype=float)


def model_window(load: pd.Series, as_of: pd.Timestamp) -> pd.Series:
    """The 21 days before `as_of` on a regular hourly grid, extreme values capped.

    Missing hours stay missing: the Kalman filter behind the model skips them.
    """
    window = load[(load.index >= as_of - HISTORY) & (load.index < as_of)]
    if window.empty:
        raise ValueError(f"no consumption in the 21 days before {as_of}")
    window = window.reindex(pd.date_range(window.index[0], as_of - HOUR, freq="h"))
    q1, q3 = window.quantile([0.25, 0.75])
    return window.clip(lower=0, upper=q3 + OUTLIER_IQR_FACTOR * (q3 - q1))
