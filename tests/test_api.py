from datetime import timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from linky_forecast import store
from linky_forecast.api import app

ISSUED = pd.Timestamp("2026-03-27 11:00", tz="UTC")


@pytest.fixture
def client(database):
    return TestClient(app)


def save(conn, issued_at, predicted):
    hours = pd.date_range(issued_at, periods=72, freq="h")
    frame = pd.DataFrame({"predicted": predicted, "lower": 0.25, "upper": 2.0}, index=hours)
    store.save_forecast(conn, issued_at, frame, "test")
    conn.commit()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_no_forecast_is_404(client):
    assert client.get("/forecast/latest").status_code == 404
    assert client.get("/forecast/consumption", params={"date": "2026-03-28"}).status_code == 404
    assert client.get("/forecast/consumption").status_code == 422


def test_latest_returns_the_72_hours_of_the_last_run(client, conn):
    save(conn, ISSUED, 1.0)
    save(conn, ISSUED + timedelta(hours=6), 1.5)
    body = client.get("/forecast/latest").json()
    assert body["issued_at"] == "2026-03-27T17:00:00Z"
    assert len(body["predictions"]) == 72
    assert body["predictions"][0] == {
        "hour": "2026-03-27T17:00:00Z",
        "predicted": 1.5,
        "lower": 0.25,
        "upper": 2.0,
    }


def test_a_day_is_a_household_day_and_newer_runs_win(client, conn):
    """28 March starts at 23:00 UTC in Paris; 29 March has 23 hours, the clocks go forward."""
    save(conn, ISSUED, 1.0)
    save(conn, ISSUED + timedelta(hours=18), 1.5)
    day = client.get("/forecast/consumption", params={"date": "2026-03-28"}).json()["predictions"]
    assert len(day) == 24
    assert day[0]["hour"] == "2026-03-27T23:00:00Z"
    assert [h["predicted"] for h in day] == [1.0] * 6 + [1.5] * 18
    assert len(client.get("/forecast/consumption", params={"date": "2026-03-29"}).json()["predictions"]) == 23
