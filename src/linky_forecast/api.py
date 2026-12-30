"""HTTP API: read-only access to the stored forecasts."""

from datetime import date as Date
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import psycopg
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import HOUSEHOLD_TIME, store

HOUSEHOLD_ZONE = ZoneInfo(HOUSEHOLD_TIME)

app = FastAPI(title="Linky load forecast", version="0.1.0")


class HourlyForecast(BaseModel):
    hour: datetime = Field(description="Start of the hour")
    predicted: float = Field(description="Median forecast, kWh")
    lower: float = Field(description="Lower bound of the 80% interval, kWh")
    upper: float = Field(description="Upper bound of the 80% interval, kWh")


class DayForecast(BaseModel):
    date: Date
    predictions: list[HourlyForecast]


class Run(BaseModel):
    issued_at: datetime
    predictions: list[HourlyForecast]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/forecast/consumption")
def forecast_for_day(date: Date) -> DayForecast:
    """The hours of one calendar day in the household's time zone, each from the latest run covering it."""
    start = datetime.combine(date, time.min, HOUSEHOLD_ZONE)
    end = datetime.combine(date + timedelta(days=1), time.min, HOUSEHOLD_ZONE)
    with psycopg.connect() as conn:
        hours = store.forecast_between(conn, start, end)
    if not hours:
        raise HTTPException(404, "no forecast for this date")
    return DayForecast(date=date, predictions=hours)


@app.get("/forecast/latest")
def latest_forecast() -> Run:
    """The whole 72-hour horizon of the most recent run."""
    with psycopg.connect() as conn:
        issued_at = store.latest_run(conn)
        if issued_at is None:
            raise HTTPException(404, "no forecast yet")
        frame = store.read_forecast(conn, issued_at)
    return Run(issued_at=issued_at, predictions=frame.reset_index().to_dict("records"))
