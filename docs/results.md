# Results

Raw outputs are not published: they come from the readings of one household.

## Data

Readings from 2 February to 20 March 2026, 1,019 reliable hours. The hourly SQL was checked against the production table of the time: 5,765 of its 5,773 rows are identical. The eight others all date from 17 March, 08:00 UTC, or later: seven were hours stored as zero although the index had moved, and one was the hour still open when the readings stop.

The errors below do not come from that table as it was stored. Until 17 March production repeated the last index of the idle tariffs every hour, which hides when a tariff was really read. Its 5,773 rows were first reduced to the 1,451 distinct readings, the form `raw.record_reading` produces, then passed through the published SQL. The script for this step is not published.

## Protocol

The protocol was written before the methods were compared.

- A forecast every six hours, 72 hours ahead, from the 21 days before it. Retraining on Sundays at 00:00 UTC, as in production.
- Modelling choices were made on the first period, 34 runs. The second period, 40 runs, was kept for evaluation.
- All methods are scored on the same (run, hour) pairs: 2,428 out of 2,448 in the first period, 2,232 out of 2,880 in the second.

The pairs left out of the second period are not missing measurements: all its hours were measured. A gap in the readings just before it left holes in the two references that copy a past hour: 468 pairs have no value a week earlier, 180 others none a day earlier. In the first period, 13 pairs were not measured and 7 have no value a week earlier. Over all 2,880 pairs of the second period, the model's error is 0.347 and the hourly average's 0.299: the ranking does not come from the selection.

Two rules were tightened after the evaluation had been seen, because they were wrong and not to improve a score: which hours count as reliable after an outage, and the rejection of explosive fits. On the 2,232 held-out pairs the model's error moved from 0.345 to 0.342.

## Errors

| 23 Feb to 6 Mar, choices | MAE | RMSE | Bias | In the 80% interval |
|---|---|---|---|---|
| SARIMA | 0.269 | 0.395 | +0.062 | 78% |
| Same hour, previous day | 0.310 | 0.495 | +0.093 | |
| Same hour, previous week | 0.402 | 0.590 | +0.164 | |
| Mean of that hour over 21 days | 0.353 | 0.426 | +0.173 | |

| 8 to 20 Mar, held out | MAE | RMSE | Bias | In the 80% interval |
|---|---|---|---|---|
| SARIMA | 0.342 | 0.445 | -0.051 | 82% |
| Same hour, previous day | 0.458 | 0.616 | +0.032 | |
| Same hour, previous week | 0.310 | 0.468 | -0.142 | |
| Mean of that hour over 21 days | 0.296 | 0.400 | -0.091 | |

In kWh per hour. Dates are those of the hours forecast. A possible reason, not tested: the model leans on the last three days, while the hourly average changes slowly. Two periods are not enough to say which method would win over a year.

## Run it on your own data

```bash
uv run linky backtest --csv hourly.csv
```

The file has the columns `hour` (with a time zone) and `consumption_kwh`, and covers at least 24 days: 21 of history, then 72 hours to forecast. Runs are issued at 00:00, 06:00, 12:00 and 18:00 UTC, so a file that starts between two of them needs a few hours more. Leave out the hours that were not measured, and those that carry the energy of an outage. `--first` and `--last` bound the runs; the figures above used `--first 2026-02-23T12 --last 2026-03-03T18` and `--first 2026-03-08T00 --last 2026-03-17T18`.

After `make demo`, the same comparison runs on the synthetic household:

```bash
docker compose run --rm jobs linky backtest
```

The household is generated up to the current hour, so its figures vary with the date. The hourly average beats the model there too, about 0.17 against 0.21 kWh when this page was written. That confirms nothing about real homes: the generator repeats a fixed daily profile with noise, which is the case an hourly average fits best.
