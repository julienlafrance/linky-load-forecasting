import numpy as np
import pandas as pd
import pytest

from linky_forecast import backtest, cli, model
from linky_forecast.synthetic import hourly_consumption

AS_OF = pd.Timestamp("2026-05-25", tz="UTC")


def test_references_on_a_series_that_counts_the_hours():
    """The value of an hour is its rank, so each reference can be read off directly."""
    index = pd.date_range(AS_OF - pd.Timedelta(days=21), periods=21 * 24 + 72, freq="h")
    load = pd.Series(np.arange(len(index), dtype=float), index=index)
    result = backtest.references(load, AS_OF)
    now = 21 * 24
    day = result["same hour, previous day"]
    assert [day.iloc[0], day.iloc[23], day.iloc[24], day.iloc[71]] == [now - 24, now - 1, now - 24, now - 1]
    assert result["same hour, previous week"].iloc[71] == now + 71 - 168
    assert result["mean of the hour over 21 days"].iloc[5] == pytest.approx(5 + 24 * 10)


def test_all_methods_are_scored_on_the_same_pairs():
    hours = pd.date_range(AS_OF, periods=3, freq="h")
    a = pd.DataFrame({"predicted": [1.0, 2.0, 3.0], "lower": 0.0, "upper": 2.5, "method": "a"}, index=hours)
    b = pd.DataFrame(
        {"predicted": [np.nan, 1, 1], "lower": np.nan, "upper": np.nan, "method": "b"}, index=hours
    )
    table = pd.concat([a, b]).assign(as_of=AS_OF, observed=[1.0, 1.0, 5.0] * 2)
    errors = backtest._errors(table.rename_axis("hour").reset_index())
    assert list(errors["pairs"]) == [2, 2]
    assert errors.loc["a", "mae_kwh"] == pytest.approx((1 + 2) / 2)
    assert errors.loc["b", "mae_kwh"] == pytest.approx((0 + 4) / 2)
    assert errors.loc["a", "coverage_80"] == pytest.approx(0.5)


def test_a_forecast_does_not_see_the_future(monkeypatch):
    monkeypatch.setattr(model, "CANDIDATES", model.CANDIDATES[:1])
    load = hourly_consumption(AS_OF + pd.Timedelta(days=3), days=24, seed=5)
    altered = load.copy()
    altered[altered.index >= AS_OF] = 7.0
    seen = []
    monkeypatch.setattr(backtest, "_errors", lambda table: seen.append(table))
    for series in (load, altered):
        backtest.run(series, AS_OF, AS_OF)
    pd.testing.assert_series_equal(seen[0]["predicted"], seen[1]["predicted"])
    assert not seen[0]["observed"].equals(seen[1]["observed"])


def csv_of(tmp_path, hours):
    load = hourly_consumption(AS_OF, days=30, seed=5).iloc[:hours]
    path = tmp_path / "hourly.csv"
    load.rename_axis("hour").rename("consumption_kwh").to_csv(path)
    return str(path)


@pytest.mark.parametrize(("hours", "message"), [(24 * 24 - 1, "24 days in all"), (0, "no consumption")])
def test_a_file_that_is_too_short_is_refused_with_the_reason(tmp_path, monkeypatch, hours, message):
    monkeypatch.setattr("sys.argv", ["linky", "backtest", "--csv", csv_of(tmp_path, hours)])
    with pytest.raises(SystemExit, match=message):
        cli.main()


def test_24_days_are_enough_for_one_forecast(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(model, "CANDIDATES", model.CANDIDATES[:1])
    monkeypatch.setattr("sys.argv", ["linky", "backtest", "--csv", csv_of(tmp_path, 24 * 24)])
    cli.main()
    assert capsys.readouterr().out.startswith("1 forecasts issued")
