"""The scheduled jobs: training (weekly) and forecasting (every six hours).

Both take the reference time as an argument, so that a past run can be replayed.
"""

import pandas as pd

from . import monitoring, registry, store
from .model import FittedModel, forecast, train
from .series import HISTORY, load_hourly, model_window


def run_training(conn, as_of: pd.Timestamp) -> FittedModel:
    """Train on the 21 days before `as_of` and register the model."""
    window = model_window(load_hourly(conn, as_of - HISTORY, as_of), as_of)
    model, aic = train(window)
    registry.save(model, aic, as_of)
    print(f"trained {model.label} on {window.count()} observed hours")
    return model


def run_forecast(conn, as_of: pd.Timestamp) -> pd.DataFrame:
    """Score the elapsed forecasts, check drift, then forecast the next 72 hours."""
    for issued_at, result in monitoring.score_elapsed_forecasts(conn, as_of).items():
        print(
            f"forecast of {issued_at:%Y-%m-%d %H:%M} UTC: MAE {result['mae_kwh']:.3f} kWh, "
            f"{result['coverage_80']:.0%} of {result['scored_hours']} hours inside the interval"
        )
    print(f"drift: {monitoring.check_drift(conn, as_of)}")
    window = model_window(load_hourly(conn, as_of - HISTORY, as_of), as_of)
    model = registry.load_latest(as_of)
    result = forecast(window, model)
    store.save_forecast(conn, as_of, result, model.label)
    print(f"stored {len(result)} hours from {result.index[0]:%Y-%m-%d %H:%M} UTC with {model.label}")
    return result
