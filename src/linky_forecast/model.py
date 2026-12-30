"""Seasonal ARIMA on the logarithm of hourly consumption.

Consumption is positive and skewed: a few hours a day are several times the median. On the log
scale the errors are closer to symmetric, and the interval cannot fall below zero by much.
"""

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from statsmodels.tools.sm_exceptions import ConvergenceWarning
from statsmodels.tsa.statespace.sarimax import SARIMAX

CANDIDATES = [
    ((1, 0, 0), (1, 1, 0, 24)),
    ((2, 0, 0), (1, 1, 0, 24)),
    ((2, 0, 0), (2, 1, 0, 24)),
    ((2, 0, 1), (2, 1, 0, 24)),
    ((3, 0, 0), (2, 1, 0, 24)),
]
SELECTION_SHARE = 0.7
HORIZON_HOURS = 72
LOG_OFFSET_KWH = 0.1


@dataclass(frozen=True)
class FittedModel:
    """What a forecast needs from training: the order and its parameters."""

    order: tuple
    seasonal_order: tuple
    params: tuple[float, ...]

    @property
    def label(self) -> str:
        return f"SARIMA{self.order}x{self.seasonal_order}"


def _sarimax(series: pd.Series, order: tuple, seasonal_order: tuple) -> SARIMAX:
    return SARIMAX(
        series,
        order=order,
        seasonal_order=seasonal_order,
        enforce_stationarity=False,
        enforce_invertibility=False,
    )


def _fit(series: pd.Series, order: tuple, seasonal_order: tuple):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        return _sarimax(series, order, seasonal_order).fit(disp=False)


def _aic(fit, skipped: int) -> float:
    """AIC without the first `skipped` hours.

    Each order discards its own number of initial hours from the likelihood; AIC values only
    compare when they cover the same hours.
    """
    return 2 * len(fit.params) - 2 * float(fit.llf_obs[skipped:].sum())


def train(window: pd.Series) -> tuple[FittedModel, dict[str, float]]:
    """Pick the candidate with the lowest AIC on the first 70 % of the window, then refit it on all of it."""
    window = np.log(window + LOG_OFFSET_KWH)
    head = window.iloc[: int(len(window) * SELECTION_SHARE)]
    fits = {spec: _fit(head, *spec) for spec in CANDIDATES}
    skipped = max(fit.loglikelihood_burn for fit in fits.values())
    aic = {spec: _aic(fit, skipped) for spec, fit in fits.items()}
    order, seasonal_order = min(aic, key=aic.get)
    params = _fit(window, order, seasonal_order).params
    model = FittedModel(order, seasonal_order, tuple(float(p) for p in params))
    return model, {f"SARIMA{o}x{s}": float(value) for (o, s), value in aic.items()}


def forecast(window: pd.Series, model: FittedModel, hours: int = HORIZON_HOURS) -> pd.DataFrame:
    """Forecast the hours that follow the window, without refitting.

    `predicted` is the median of the forecast distribution, `lower` and `upper` bound 80 % of it.
    """
    window = np.log(window + LOG_OFFSET_KWH)
    state = _sarimax(window, model.order, model.seasonal_order).filter(np.array(model.params))
    result = state.get_forecast(hours)
    interval = np.asarray(result.conf_int(alpha=0.20))
    log_scale = pd.DataFrame(
        {"predicted": result.predicted_mean, "lower": interval[:, 0], "upper": interval[:, 1]}
    )
    return (np.exp(log_scale) - LOG_OFFSET_KWH).clip(lower=0)
