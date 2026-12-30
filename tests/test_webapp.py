import pandas as pd
import requests
from streamlit.testing.v1 import AppTest

from linky_forecast import webapp

RUN = {
    "issued_at": "2026-05-04T10:00:00Z",
    "predictions": [
        {"hour": f"2026-05-04T{hour}:00:00Z", "predicted": kwh, "lower": 0.1, "upper": 2.0}
        for hour, kwh in ((10, 0.5), (11, 1.5), (12, 0.25))
    ],
}


def page(monkeypatch, fetch):
    monkeypatch.setattr(webapp, "fetch_latest", fetch)
    return AppTest.from_string("from linky_forecast import webapp; webapp.main()").run()


def test_page_shows_peak_and_total_in_household_time(monkeypatch):
    app = page(monkeypatch, lambda: RUN)
    assert not app.exception
    assert [metric.value for metric in app.metric] == ["1.50 kWh", "2.2 kWh"]
    assert app.metric[0].label == "Highest hour: Monday 13:00"


def test_page_says_when_the_api_is_down_or_empty(monkeypatch):
    def unreachable():
        raise requests.ConnectionError

    assert "does not answer" in page(monkeypatch, unreachable).error[0].value
    assert "No forecast" in page(monkeypatch, lambda: None).warning[0].value


def test_chart_draws_the_interval_and_the_median():
    upper, lower, median = webapp.chart(webapp.to_frame(RUN)).data
    assert list(median.y) == [0.5, 1.5, 0.25]
    assert set(lower.y) == {0.1} and set(upper.y) == {2.0}
    assert lower.fill == "tonexty"
    assert pd.Timestamp(median.x[0]).hour == 12
