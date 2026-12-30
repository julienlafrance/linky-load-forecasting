import numpy as np
import pandas as pd
import pytest

from linky_forecast.series import model_window, trusted_hours


def hourly(start, values):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="h", tz="UTC"), dtype=float)


def test_the_hour_after_a_gap_is_dropped():
    load = pd.concat([hourly("2026-05-04 00:00", [9, 1, 2]), hourly("2026-05-04 08:00", [50, 3])])
    kept = trusted_hours(load)
    assert list(kept) == [1, 2, 3]
    assert [hour.hour for hour in kept.index] == [1, 2, 9]


def test_missing_hours_stay_missing_up_to_the_issue_time():
    load = pd.concat([hourly("2026-05-04 00:00", [1, 1]), hourly("2026-05-04 04:00", [1, 1])])
    window = model_window(load, pd.Timestamp("2026-05-04 08:00", tz="UTC"))
    assert len(window) == 8
    assert np.isnan(window.iloc[[2, 3, 6, 7]]).all()


def test_extreme_values_are_capped_at_q3_plus_three_iqr():
    """Values 1, 2, 3, 4, 100: Q1 = 2, Q3 = 4, so the cap is 4 + 3 x 2 = 10."""
    window = model_window(hourly("2026-05-04 00:00", [1, 2, 3, 4, 100]), pd.Timestamp("2026-05-04 05:00Z"))
    assert list(window) == [1, 2, 3, 4, 10]


def test_no_data_is_an_error():
    with pytest.raises(ValueError, match="no consumption"):
        model_window(hourly("2026-01-01 00:00", [1, 1]), pd.Timestamp("2026-05-04 05:00Z"))
