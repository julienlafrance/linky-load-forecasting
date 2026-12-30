# Architecture

## Tables

Created by [`sql/01_schema.sql`](../sql/01_schema.sql).

| Table | One row per | Written by |
|---|---|---|
| `raw.linky` | meter message | `raw.record_reading` |
| `silver.meter_index` | hour and tariff: the last index measured | `raw.record_reading` |
| `silver.tariff` | tariff: day colour and off-peak (HC) or peak (HP) | schema |
| `gold.hourly_consumption` | hour and tariff: kWh, and whether the value is reliable | `gold.refresh_hourly_consumption` |
| `gold.forecast` | run and hour: median, 80% interval, model | `linky forecast` |
| `gold.forecast_score` | run whose 72 hours have elapsed | `linky forecast` |
| `gold.drift_check` | drift test | `linky forecast` |

A Tempo contract has six prices, so the meter keeps six counters, and only the one in force moves. The model works on their sum.

## Jobs

| Kestra flow | When | What it runs |
|---|---|---|
| `linky_ingest` | each MQTT message | `CALL raw.record_reading(...)` |
| `linky_hourly` | minute 5 of every hour | `CALL gold.refresh_hourly_consumption()` |
| `linky_train` | Sunday, 00:10 | `linky train` |
| `linky_forecast` | 00:15, 06:15, 12:15, 18:15 | `linky forecast` |

The flows expect these keys in the Kestra key-value store: `PG_JDBC`, `PG_HOST`, `PG_DATABASE`, `PG_USER`, `PG_PASSWORD`, `MLFLOW_TRACKING_URI`, `MQTT_SERVER`, `MQTT_CLIENT_ID`, `MQTT_USER`, `MQTT_PASSWORD`. The Kestra image must have the `linky` command installed. The tests check the flows without a server: no credential in the files, and every procedure or command they call exists.

## Model

`linky train` takes the last 21 days, caps values above Q3 + 3 IQR and works on log(kWh + 0.1). It fits five SARIMA orders with a daily season on the first 70% of the window, keeps the lowest AIC and refits that order on the whole window. Each training is an MLflow run that stores the order, the parameters and the AIC of each candidate whose fit is stable.

`linky forecast` applies the last model trained by its reference time to the last 21 days without refitting. The central value is a median: the sum of 72 medians is not the median of the total.

## API

| Route | Answer |
|---|---|
| `GET /forecast/latest` | the 72 hours of the last run |
| `GET /forecast/consumption?date=2026-05-04` | one calendar day in Europe/Paris, each hour from the last run covering it |
| `GET /health` | `{"status": "ok"}`; does not check the database |

There is no authentication; Compose only publishes the ports on `127.0.0.1`.
