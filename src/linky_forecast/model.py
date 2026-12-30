"""Seasonal ARIMA on the logarithm of hourly consumption.

Consumption is positive and skewed: a few hours a day are several times the median.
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


def _is_stable(fit) -> bool:
    """Whether the autoregressive and moving-average parts both forget the past."""
    return bool((np.abs(fit.arroots) > 1).all() and (np.abs(fit.maroots) > 1).all())


def train(window: pd.Series) -> tuple[FittedModel, dict[str, float]]:
    """Pick the candidate with the lowest AIC on the first 70 % of the window, then refit it on all of it.

    The optimiser sometimes ends on an explosive solution, with a meaningless AIC that beats all the
    others and forecasts that overflow. Such fits are discarded, before and after the refit.
    """
    window = np.log(window + LOG_OFFSET_KWH)
    head = window.iloc[: int(len(window) * SELECTION_SHARE)]
    fits = {spec: _fit(head, *spec) for spec in CANDIDATES}
    skipped = max(fit.loglikelihood_burn for fit in fits.values())
    aic = {spec: _aic(fit, skipped) for spec, fit in fits.items() if _is_stable(fit)}
    for order, seasonal_order in sorted(aic, key=aic.get):
        final = _fit(window, order, seasonal_order)
        if _is_stable(final):
            model = FittedModel(order, seasonal_order, tuple(float(p) for p in final.params))
            return model, {f"SARIMA{o}x{s}": value for (o, s), value in aic.items()}
    raise RuntimeError("no candidate order has a stable fit on this window")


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
    if not np.isfinite(log_scale.to_numpy()).all():
        raise FloatingPointError(f"{model.label} gives a forecast that is not finite")
    return (np.exp(log_scale) - LOG_OFFSET_KWH).clip(lower=0)
