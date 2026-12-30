"""Forecast table: write each run, read the latest one or one day."""

from datetime import datetime

import pandas as pd

COLUMNS = ["hour", "predicted", "lower", "upper"]


def save_forecast(conn, issued_at: datetime, forecast: pd.DataFrame, model: str) -> None:
    """Store one run. Earlier runs are kept, so that each can be scored over its whole horizon."""
    conn.execute("DELETE FROM gold.forecast WHERE issued_at = %s", (issued_at,))
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO gold.forecast VALUES (%s, %s, %s, %s, %s, %s)",
            [(issued_at, r.Index, r.predicted, r.lower, r.upper, model) for r in forecast.itertuples()],
        )


def read_forecast(conn, issued_at: datetime) -> pd.DataFrame:
    """One stored run, indexed by hour."""
    rows = conn.execute(
        """SELECT hour, predicted_kwh, lower_kwh, upper_kwh FROM gold.forecast
           WHERE issued_at = %s ORDER BY hour""",
        (issued_at,),
    ).fetchall()
    frame = pd.DataFrame(rows, columns=COLUMNS).set_index("hour")
    frame.index = pd.DatetimeIndex(frame.index).tz_convert("UTC")
    return frame


def latest_run(conn) -> datetime | None:
    """Issue time of the most recent run."""
    return conn.execute("SELECT max(issued_at) FROM gold.forecast").fetchone()[0]


def forecast_between(conn, start: datetime, end: datetime) -> list[dict]:
    """For each hour in [start, end), the value from the most recent run that covers it."""
    rows = conn.execute(
        """SELECT DISTINCT ON (hour) hour, predicted_kwh, lower_kwh, upper_kwh FROM gold.forecast
           WHERE hour >= %s AND hour < %s ORDER BY hour, issued_at DESC""",
        (start, end),
    ).fetchall()
    return [dict(zip(COLUMNS, row, strict=True)) for row in rows]
