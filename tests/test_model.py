import numpy as np
import pandas as pd
import pytest

from linky_forecast import model as m
from linky_forecast.synthetic import hourly_consumption

END = pd.Timestamp("2026-05-25", tz="UTC")


@pytest.fixture(scope="module")
def window():
    return hourly_consumption(END, days=21, seed=3)


def expected_by_hand(window, phi, hours):
    """SARIMA(1,0,0)(1,1,0)[24] with a zero seasonal term.

    The change from the day before shrinks by phi every hour.
    """
    log = np.log(window.to_numpy() + m.LOG_OFFSET_KWH)
    change = log[-1] - log[-25]
    values = list(log)
    for _ in range(hours):
        change *= phi
        values.append(values[-24] + change)
    return np.exp(values[-hours:]) - m.LOG_OFFSET_KWH


@pytest.mark.parametrize(
    ("order", "seasonal_order", "params"),
    [
        ((1, 0, 0), (1, 1, 0, 24), (0.6, 0.0, 0.1)),
        ((2, 0, 0), (1, 1, 0, 24), (0.6, 0.0, 0.0, 0.1)),
        ((2, 0, 0), (2, 1, 0, 24), (0.6, 0.0, 0.0, 0.0, 0.1)),
        ((2, 0, 1), (2, 1, 0, 24), (0.6, 0.0, 0.0, 0.0, 0.0, 0.1)),
        ((3, 0, 0), (2, 1, 0, 24), (0.6, 0.0, 0.0, 0.0, 0.0, 0.1)),
    ],
)
def test_every_candidate_is_applied_with_its_own_order(window, order, seasonal_order, params):
    """All five reduce to the same recursion when their extra parameters are zero."""
    assert (order, seasonal_order) in m.CANDIDATES
    result = m.forecast(window, m.FittedModel(order, seasonal_order, params), hours=30)
    np.testing.assert_allclose(result["predicted"], expected_by_hand(window, 0.6, 30), rtol=1e-3)


def test_interval_holds_80_percent_one_hour_ahead(window):
    """One hour ahead, the log error is normal with the model's variance: 1.2816 sigma on each side."""
    fitted = m.FittedModel((1, 0, 0), (1, 1, 0, 24), (0.6, 0.0, 0.09))
    first = m.forecast(window, fitted, hours=1).iloc[0] + m.LOG_OFFSET_KWH
    assert np.log(first["upper"] / first["predicted"]) == pytest.approx(1.2816 * 0.3, rel=1e-3)
    assert np.log(first["predicted"] / first["lower"]) == pytest.approx(1.2816 * 0.3, rel=1e-3)


def test_aic_covers_the_same_hours_for_every_candidate(window):
    log = np.log(window + m.LOG_OFFSET_KWH)
    small, large = (m._fit(log, *m.CANDIDATES[i]) for i in (0, 4))
    assert small.loglikelihood_burn < large.loglikelihood_burn
    skipped = large.loglikelihood_burn
    assert m._aic(large, skipped) == pytest.approx(large.aic)
    assert m._aic(small, skipped) == pytest.approx(6 - 2 * small.llf_obs[skipped:].sum())


def test_training_keeps_the_lowest_aic_and_survives_an_outage(window):
    window = window.copy()
    window.iloc[200:226] = np.nan
    fitted, aic = m.train(window)
    assert fitted.label == min(aic, key=aic.get)
    assert len(aic) == 5
    result = m.forecast(window, fitted)
    assert len(result) == 72
    assert result.index[0] == END
    assert (result["lower"] >= 0).all()
    assert result["predicted"].between(result["lower"], result["upper"]).all()


EXPLOSIVE = m.FittedModel((2, 0, 1), (2, 1, 0, 24), (2.5, -1.2, -2.0, -0.4, -0.2, 0.2))


def test_an_explosive_fit_is_discarded_even_with_the_lowest_aic(window, monkeypatch):
    fit, aic = m._fit, m._aic

    def sometimes_explosive(series, order, seasonal_order):
        if order == EXPLOSIVE.order:
            return m._sarimax(series, order, seasonal_order).filter(np.array(EXPLOSIVE.params))
        return fit(series, order, seasonal_order)

    monkeypatch.setattr(m, "_fit", sometimes_explosive)
    monkeypatch.setattr(m, "_aic", lambda f, n: -1e9 if f.model.order == EXPLOSIVE.order else aic(f, n))
    fitted, scores = m.train(window)
    assert fitted.order != EXPLOSIVE.order
    assert len(scores) == 4


def test_a_forecast_that_overflows_is_an_error(window):
    with np.errstate(all="ignore"), pytest.raises(FloatingPointError, match="not finite"):
        m.forecast(window, EXPLOSIVE, hours=2000)
