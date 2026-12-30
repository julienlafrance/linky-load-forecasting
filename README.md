# Linky load forecasting

Forecasts a household's electricity consumption for the next 72 hours, hour by hour, from the readings of its Linky meter (the French smart meter).

![One 72-hour forecast of the synthetic household, with its 80 % interval and the consumption that followed](docs/forecast.png)

*Synthetic household; redraw with `make figure`.*

The pipeline ran on a real meter in February and March 2026. The code in this repository, replayed on those readings, gives:

| Mean absolute error, kWh per hour | 23 Feb to 6 Mar (used to choose the model) | 8 to 20 Mar (held out) |
|---|---|---|
| *Mean consumption of the scored hours* | *0.41* | *0.58* |
| **SARIMA, this repository** | **0.269** | **0.342** |
| Same hour, previous day | 0.310 | 0.458 |
| Same hour, previous week | 0.402 | 0.310 |
| Mean of that hour over 21 days | 0.353 | **0.296** |

**On the held-out period the model loses to a plain hourly average.** Its error is 59 % of the mean consumption there, and its 80 % interval held 82 % of the hours. The readings are private and not in the repository; [docs/results.md](docs/results.md) gives the protocol and the command.

## Try it

You need Docker, with about 3 GB free for the image, and `make`.

```bash
git clone https://github.com/julienlafrance/linky-load-forecasting.git
cd linky-load-forecasting
make demo
```

This creates 45 days of readings for an invented household, computes its hourly consumption, trains the model, replays the forecast of three days ago, then forecasts from now. It ends with:

```
seeded 4196 readings, 1049 hours of consumption out of 1080
trained SARIMA(2, 0, 0)x(2, 1, 0, 24) on 472 observed hours
drift: False
stored 72 hours from 2026-12-27 12:00 UTC with SARIMA(2, 0, 0)x(2, 1, 0, 24)
forecast of 2026-12-27 12:00 UTC: MAE 0.255 kWh, 68% of 72 hours inside the interval
drift: False
stored 72 hours from 2026-12-30 12:00 UTC with SARIMA(2, 0, 0)x(2, 1, 0, 24)
the API serves the same 72 hours, 31.5 kWh in total
```

The forecast is then at <http://localhost:8501> and the API at <http://localhost:8000/docs>. `make clean` removes the containers, their data and the image.

![Web page of the demo: highest hour, sum of the hourly medians and the 72-hour chart](docs/webapp.png)

`make test` and `make lint` need [uv](https://docs.astral.sh/uv/); the SQL and API tests start their own PostgreSQL container.

## How it works

```
meter ─ MQTT ─> raw.linky ─> silver.meter_index ─> gold.hourly_consumption
                every         last index of each     difference between
                message       hour and tariff        successive indexes
                                                          │
                          MLflow <── linky train ─────────┤  weekly
                             └─────> linky forecast ──────┘  every six hours
                                          │
                                     gold.forecast ─> FastAPI ─> Streamlit
```

Kestra schedules the jobs from the four flows in [`orchestration/kestra`](orchestration/kestra). The demo runs the same SQL and commands without Kestra or MQTT. More in [docs/architecture.md](docs/architecture.md).

## Design choices

- **Consumption is a difference of indexes, computed in SQL.** The meter reports cumulative counters, one for each of the six tariffs, never the consumption of an hour. After an outage, the first index of each tariff carries all the energy used meanwhile; these hours are marked unreliable instead of becoming false peaks.
- **Missing hours stay missing.** SARIMA runs on a Kalman filter, which skips them. Filling them with straight lines gave the model observations that never happened.
- **The model is compared with references that need no training,** on the same hours. `linky backtest` replays the production schedule on past data to do so; in service, every run is kept and scored over its full 72 hours.
- **Every job takes a reference time** (`--as-of`), so a past run can be replayed on what was known then.

## Where to start reading

1. [`sql/02_procedures.sql`](sql/02_procedures.sql): from meter messages to hourly consumption.
2. [`src/linky_forecast/model.py`](src/linky_forecast/model.py): selection, training and forecast.
3. [`tests/test_hourly_consumption.py`](tests/test_hourly_consumption.py): the SQL on cases worked out by hand.

## Limits

- One household, 47 days, end of winter. Forecasts issued every six hours overlap, so the 40 held-out runs are far from 40 independent trials.
- No weather, no calendar: the model only sees past consumption.
- The drift test compares the last 21 days with the previous 21. In production it raised an alert at each of its 43 recorded checks, so it did not separate one check from another.
- The training and forecast flows were validated by a Kestra 2.1.3 server but not executed there; the two others were, with a local MQTT broker.

## Background

Team project for an MLOps course, reworked for publication. The original did not start on an empty database, and replaying it against its own production tables exposed several defects: [docs/corrections.md](docs/corrections.md) lists them, with the measured effect of those that change the forecast.

Licence: [MIT](LICENSE).
