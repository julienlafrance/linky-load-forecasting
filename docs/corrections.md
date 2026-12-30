# Corrections

The original project was replayed against an export of its production database: the readings, the hourly table and the forecasts it had stored. Each correction in the table of effects has its own commit; the smaller ones are sometimes grouped.

## What production really forecast from

The forecast ran at the top of the hour, but the hourly table was refreshed at minute 5. The last observation therefore held five minutes of consumption instead of sixty.

Production still held 150 forecast values from 14 runs: 72 from the last one and six from each of the others, whose later hours had been overwritten. Replaying them with the last hour cut at minute 5 gives these values back with a mean difference of 0.002 kWh. With the full last hour the difference is 0.28 kWh. The training time was not recorded; 17 March, 10:00 UTC was assumed.

## Effect on the error

Held-out runs of 8 to 17 March, 2,268 (run, hour) pairs. Each line adds one correction to the previous one.

| | MAE, 72 hours | MAE, first hour | In the 80% interval |
|---|---|---|---|
| As deployed | 0.401 | 0.436 | 85% |
| Last hour complete | 0.411 | 0.341 | 84% |
| Forecast with the order that was trained | 0.443 | 0.299 | 88% |
| Orders compared on the same hours | 0.443 | 0.299 | 88% |
| Outages treated as missing data | 0.374 | 0.289 | 82% |
| Model fitted on log consumption | 0.342 | 0.241 | 80% |

The first two corrections make the 72-hour error worse. They are kept because the old behaviour was wrong. These figures come from a separate script, not published, written before the reliability rule below was refined, hence the slightly different set of hours from [results.md](results.md). The last line and that page both show 0.342, by coincidence: without the 36 pairs whose references came from an hour carrying outage energy, the error here is 0.345, and the refined rule brings it to 0.342.

## List

| Before | After |
|---|---|
| The first forecast failed: it read a table created at the end of the same run | The schema creates every table |
| Hourly SQL took MAX - MIN within the hour, on a table with one row per hour: always zero | Difference with the previous index of the same tariff |
| The refresh looked back three hours: a longer stop lost the hours in between | It restarts three hours before the last stored hour, however old |
| Unfinished hours were stored and used | An hour is stored once it is over |
| Training chose among five orders, the forecast always applied (2,0,0)(2,1,0): a crash for two of them, wrong values for two others. With (2,0,1) a negative seasonal coefficient was read as the variance, and the interval was NaN | The stored order is applied |
| AIC compared over 277 to 303 hours depending on the order | Same hours for all |
| Outages filled with straight lines, and their energy counted in the hour that followed | Missing hours skipped, rows carrying outage energy marked, tariff by tariff |
| An explosive fit could win the selection and forecast NaN without an error; seen on one real window | Unstable fits are discarded, a forecast that is not finite raises an error |
| Each run deleted the hours it covered from earlier runs: scores rested on two to five hours | All runs are kept and scored over 72 hours |
| The drift test compared filled and capped hours with untouched ones | Reliable hours on both sides, same test |
| A day in the API followed the time zone of the database session | A day is a day in Europe/Paris |
| The web page asked for three calendar days and missed the end of the horizon | It shows the 72 hours of the last run |

The query in the original repository cannot have produced the table that production stored; how the published one compares with it is in [results.md](results.md#data).

## Left out of this repository

Copies of the models on S3, API logs in Elasticsearch, Discord messages, the Kubernetes deployment and its rollback scripts. They depended on private servers and could not be replayed.
