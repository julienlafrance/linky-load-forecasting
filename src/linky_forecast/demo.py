"""End-to-end run on a synthetic household: readings, hourly table, training, forecasts, API."""

import os
from datetime import timedelta

import pandas as pd
import requests

from . import pipeline, synthetic
from .model import HORIZON_HOURS

DAYS = 45
SEED = 7


def run(conn, as_of: pd.Timestamp) -> None:
    """Fill the database up to `as_of`, replay a forecast made 72 hours earlier, then forecast from now."""
    readings = synthetic.seed_database(conn, as_of, DAYS, SEED)
    conn.execute("CALL gold.refresh_hourly_consumption(%s)", (as_of,))
    hours = conn.execute("SELECT count(DISTINCT hour) FROM gold.hourly_consumption").fetchone()[0]
    print(f"seeded {readings} readings, {hours} hours of consumption out of {24 * DAYS}")

    three_days_ago = as_of - timedelta(hours=HORIZON_HOURS)
    pipeline.run_training(conn, three_days_ago)
    pipeline.run_forecast(conn, three_days_ago)
    forecast = pipeline.run_forecast(conn, as_of)
    conn.commit()
    if url := os.environ.get("API_URL"):
        _check_api(url, forecast)


def _check_api(url: str, forecast: pd.DataFrame) -> None:
    response = requests.get(f"{url}/forecast/latest", timeout=10)
    response.raise_for_status()
    served = [hour["predicted"] for hour in response.json()["predictions"]]
    if served != forecast["predicted"].tolist():
        raise RuntimeError("the API does not serve the forecast that was just stored")
    print(f"the API serves the same {len(served)} hours, {sum(served):.1f} kWh in total")
