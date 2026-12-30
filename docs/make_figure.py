"""Draw docs/forecast.png: one forecast of the synthetic household, with what happened next."""

from datetime import timedelta
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from linky_forecast import HOUSEHOLD_TIME
from linky_forecast.model import HORIZON_HOURS, forecast, train
from linky_forecast.series import model_window
from linky_forecast.synthetic import hourly_consumption

AS_OF = pd.Timestamp("2026-06-10 04:00", tz="UTC")
INK, MUTED, BLUE = "#191919", "#666666", "#257de0"


def main() -> None:
    load = hourly_consumption(AS_OF + timedelta(hours=HORIZON_HOURS), days=45, seed=7)
    window = model_window(load, AS_OF)
    model, _ = train(window)
    prediction = forecast(window, model)
    observed = load[load.index >= AS_OF - timedelta(days=2)]
    observed.index, prediction.index = (s.index.tz_convert(HOUSEHOLD_TIME) for s in (observed, prediction))

    figure, axis = plt.subplots(figsize=(10, 3.8), dpi=150)
    band = {"color": BLUE, "alpha": 0.18, "linewidth": 0, "label": "80% interval"}
    axis.fill_between(prediction.index, prediction["lower"], prediction["upper"], **band)
    axis.plot(observed.index, observed, color=INK, linewidth=1.2, label="consumption")
    axis.plot(prediction.index, prediction["predicted"], color=BLUE, linewidth=2, label="forecast (median)")
    axis.axvline(AS_OF, color=MUTED, linewidth=0.8, linestyle=":")
    top = axis.get_ylim()[1]
    axis.text(AS_OF + timedelta(hours=1), top, "forecast issued", color=MUTED, fontsize=9, va="top")

    axis.set_ylim(0, top)
    axis.set_xlim(observed.index[0], observed.index[-1])
    axis.set_ylabel("kWh per hour", color=MUTED)
    axis.xaxis.set_major_locator(mdates.DayLocator(tz=HOUSEHOLD_TIME))
    axis.xaxis.set_major_formatter(mdates.DateFormatter("%a %d %b", tz=HOUSEHOLD_TIME))
    axis.grid(axis="y", color="#e6e6e6", linewidth=0.8)
    axis.set_axisbelow(True)
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.tick_params(colors=MUTED, length=0)
    axis.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncols=3, frameon=False, fontsize=9)
    figure.savefig(Path(__file__).with_name("forecast.png"), bbox_inches="tight")


if __name__ == "__main__":
    main()
