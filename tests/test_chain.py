"""Synthetic readings through the SQL, the stored forecasts and their scores."""

from datetime import timedelta

import numpy as np
import pandas as pd
import pytest

from linky_forecast import monitoring, store, synthetic
from linky_forecast.series import load_hourly

END = pd.Timestamp("2026-05-25", tz="UTC")
DAYS = 32


def test_the_sql_recovers_the_consumption_behind_the_readings(conn):
    truth = synthetic.hourly_consumption(END, DAYS, seed=1)
    synthetic.seed_database(conn, END, DAYS, seed=1)
    conn.execute("CALL gold.refresh_hourly_consumption(%s)", (END,))
    load = load_hourly(conn, truth.index[0], END)
    np.testing.assert_allclose(load, truth.loc[load.index], atol=0.0011)

    # Not usable: the silent hours, and the first index of each tariff overall and after each outage.
    silent = sum(length for _, length in synthetic.OUTAGES)
    assert 0 < len(truth) - silent - len(load) <= 6 * (1 + len(synthetic.OUTAGES))


def test_seeding_refuses_a_database_in_use(conn):
    conn.execute("CALL raw.record_reading('apparent_power', 420)")
    with pytest.raises(RuntimeError, match="already holds readings"):
        synthetic.seed_database(conn, END, DAYS, seed=1)


def flat_forecast(start, predicted):
    hours = pd.date_range(start, periods=72, freq="h")
    return pd.DataFrame({"predicted": predicted, "lower": 0.5, "upper": 1.5}, index=hours)


def test_an_elapsed_forecast_is_scored_over_72_hours_even_when_later_runs_overlap(conn):
    """Consumption is 1 kWh every hour, then 2 kWh over the last 18 hours."""
    for i in range(80):
        conn.execute(
            "INSERT INTO gold.hourly_consumption VALUES (%s, 1, %s, 0, TRUE)",
            (END - timedelta(hours=2) + timedelta(hours=i), 1.0 if i < 56 else 2.0),
        )
    for run in range(3):
        issued_at = END + timedelta(hours=6 * run)
        store.save_forecast(conn, issued_at, flat_forecast(issued_at, 1.2), "test")
    scores = monitoring.score_elapsed_forecasts(conn, END + timedelta(hours=72))
    assert list(scores) == [END]
    assert scores[END] == pytest.approx(
        {
            "mae_kwh": (54 * 0.2 + 18 * 0.8) / 72,
            "rmse_kwh": ((54 * 0.04 + 18 * 0.64) / 72) ** 0.5,
            "coverage_80": 54 / 72,
            "scored_hours": 72,
        }
    )
    assert monitoring.score_elapsed_forecasts(conn, END + timedelta(hours=72)) == {}


def test_drift_is_flagged_when_consumption_doubles(conn):
    load = synthetic.hourly_consumption(END, 42, seed=2)
    recent = load.index >= END - timedelta(days=21)
    for factor, expected in ((1, False), (2, True)):
        conn.execute("TRUNCATE gold.hourly_consumption, gold.drift_check")
        with conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO gold.hourly_consumption VALUES (%s, 1, %s, 0, TRUE)",
                list(zip(load.index, (load * np.where(recent, factor, 1)).tolist(), strict=True)),
            )
        assert monitoring.check_drift(conn, END) is expected
