"""Streamlit page: the latest 72-hour forecast, read from the API."""

import os

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

API_URL = os.environ.get("API_URL", "http://localhost:8000")
HOUSEHOLD_TIME = "Europe/Paris"
BLUE = "#257de0"


def fetch_latest() -> dict | None:
    """The latest run, or None when nothing has been forecast yet."""
    response = requests.get(f"{API_URL}/forecast/latest", timeout=10)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def to_frame(run: dict) -> pd.DataFrame:
    """Predictions indexed by household time."""
    frame = pd.DataFrame(run["predictions"])
    frame["hour"] = pd.to_datetime(frame["hour"], utc=True).dt.tz_convert(HOUSEHOLD_TIME)
    return frame.set_index("hour")


def chart(frame: pd.DataFrame) -> go.Figure:
    """Median forecast with its 80 % interval."""
    figure = go.Figure()
    hidden = {"mode": "lines", "line": {"width": 0}, "hoverinfo": "skip"}
    figure.add_scatter(x=frame.index, y=frame["upper"], showlegend=False, **hidden)
    figure.add_scatter(
        x=frame.index,
        y=frame["lower"],
        fill="tonexty",
        fillcolor="rgba(37, 125, 224, 0.18)",
        name="80 % interval",
        **hidden,
    )
    figure.add_scatter(
        x=frame.index,
        y=frame["predicted"],
        name="forecast (median)",
        line={"color": BLUE, "width": 2},
        customdata=frame[["lower", "upper"]],
        hovertemplate="%{y:.2f} kWh (%{customdata[0]:.2f} to %{customdata[1]:.2f})<extra></extra>",
    )
    figure.update_layout(
        yaxis={"title": "kWh per hour", "rangemode": "tozero"},
        xaxis={"tickformat": "%a %d, %H:%M"},
        hovermode="x unified",
        legend={"orientation": "h", "y": 1.08},
        margin={"t": 20},
    )
    return figure


def main() -> None:
    st.set_page_config(page_title="Linky load forecast", layout="wide")
    st.title("Electricity consumption, next 72 hours")
    try:
        run = fetch_latest()
    except requests.RequestException:
        st.error(f"The API does not answer at {API_URL}.")
        return
    if run is None:
        st.warning("No forecast has been stored yet.")
        return
    frame = to_frame(run)
    issued = pd.Timestamp(run["issued_at"]).tz_convert(HOUSEHOLD_TIME)
    st.caption(f"Issued {issued:%A %d %B, %H:%M}. Times are Europe/Paris.")
    peak = frame["predicted"].idxmax()
    left, right = st.columns(2)
    left.metric("Highest hour", f"{frame['predicted'].max():.2f} kWh", f"{peak:%a %H:%M}", delta_color="off")
    right.metric("Sum of the hourly medians", f"{frame['predicted'].sum():.1f} kWh")
    st.plotly_chart(chart(frame), width="stretch")
    with st.expander("Hourly values"):
        st.dataframe(frame.round(2), width="stretch")


if __name__ == "__main__":
    main()
