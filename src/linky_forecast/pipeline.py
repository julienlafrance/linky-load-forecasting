"""The scheduled jobs: training (weekly) and forecasting (every six hours).

Both take the reference time as an argument, so that a past run can be replayed.
"""

import pandas as pd

from . import registry, store
from .model import FittedModel, forecast, train
from .series import HISTORY, load_hourly, model_window


def run_training(conn, as_of: pd.Timestamp) -> FittedModel:
    """Train on the 21 days before `as_of` and register the model."""
    window = model_window(load_hourly(conn, as_of - HISTORY, as_of), as_of)
    model, aic = train(window)
    registry.save(model, aic, as_of)
    print(f"trained {model.label} on {len(window)} hours")
    return model


def run_forecast(conn, as_of: pd.Timestamp) -> pd.DataFrame:
    """Score the last elapsed forecast, check drift, then forecast the next 72 hours."""
    store.create_score_table(conn)
    past = store.score_past_forecast(conn, as_of)
    print(f"score of the last elapsed forecast: {past or 'none yet'}")
    window = model_window(load_hourly(conn, as_of - HISTORY, as_of), as_of)
    print(f"drift: {store.check_drift(conn, window, as_of)}")
    model = registry.load_latest()
    result = forecast(window, model)
    store.create_forecast_table(conn)
    store.save_forecast(conn, as_of, result, model.label)
    print(f"stored {len(result)} hours from {result.index[0]} with {model.label}")
    return result
