"""Which stored model a forecast uses, depending on its reference time."""

from datetime import timedelta

import mlflow
import pandas as pd
import pytest

from linky_forecast import pipeline, registry, synthetic
from linky_forecast.model import FittedModel

END = pd.Timestamp("2026-05-25", tz="UTC")
OLDER = FittedModel((1, 0, 0), (1, 1, 0, 24), (0.5, -0.3, 0.1))
NEWER = FittedModel((2, 0, 0), (1, 1, 0, 24), (0.5, 0.1, -0.3, 0.1))


@pytest.fixture
def two_models(conn, tmp_path, monkeypatch):
    """25 days of consumption, one model trained two days before the end and one at the end."""
    monkeypatch.chdir(tmp_path)
    previous = mlflow.get_tracking_uri()
    mlflow.set_tracking_uri(f"sqlite:///{tmp_path}/mlflow.db")
    load = synthetic.hourly_consumption(END, 25, seed=4)
    with conn.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO gold.hourly_consumption VALUES (%s, 1, %s, 0, TRUE)", list(load.items())
        )
    registry.save(OLDER, {}, END - timedelta(days=2))
    registry.save(NEWER, {}, END)
    yield conn
    mlflow.set_tracking_uri(previous)


def model_used(conn, as_of) -> str:
    pipeline.run_forecast(conn, as_of)
    return conn.execute("SELECT DISTINCT model FROM gold.forecast WHERE issued_at = %s", (as_of,)).fetchone()[
        0
    ]


def test_a_replayed_forecast_uses_the_model_of_its_time(two_models):
    assert model_used(two_models, END - timedelta(days=1)) == OLDER.label
    assert model_used(two_models, END) == NEWER.label


def test_replaying_an_old_training_does_not_replace_the_current_model(two_models):
    registry.save(OLDER, {}, END - timedelta(days=2))
    assert model_used(two_models, END) == NEWER.label


def test_without_an_earlier_model_the_forecast_stops(two_models):
    with pytest.raises(LookupError, match="no model trained by 2026-05-22"):
        pipeline.run_forecast(two_models, END - timedelta(days=3))
