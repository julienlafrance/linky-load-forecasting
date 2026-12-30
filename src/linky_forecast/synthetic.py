"""Synthetic household: the readings a Linky meter on a Tempo contract would send.

Every constant here is invented; none is fitted to a real household.
"""

from datetime import timedelta

import numpy as np
import pandas as pd

from . import HOUSEHOLD_TIME

START_INDEX_KWH = 1000.0
READINGS_PER_HOUR = 4
# Hours before the end of the series at which the meter falls silent, and for how long.
OUTAGES = ((700, 5), (330, 26))


def hourly_consumption(end: pd.Timestamp, days: int, seed: int) -> pd.Series:
    """Hourly kWh up to `end` (excluded): base load, daily and weekly habits, autocorrelated noise."""
    rng = np.random.default_rng(seed)
    hours = pd.date_range(end=end - timedelta(hours=1), periods=24 * days, freq="h")
    local = hours.tz_convert(HOUSEHOLD_TIME)
    clock, weekend = local.hour.to_numpy(), local.day_of_week.to_numpy() >= 5

    morning = 0.5 * np.exp(-(((clock - np.where(weekend, 10, 7.5)) / 1.3) ** 2))
    lunch = np.where(weekend, 0.6, 0.15) * np.exp(-(((clock - 12.5) / 1.2) ** 2))
    evening = 0.9 * np.exp(-(((clock - 19.5) / 2.0) ** 2))
    water_heater = np.where((clock >= 2) & (clock < 4), 1.1, 0.0)

    noise = np.zeros(len(hours))
    shocks = rng.normal(0, 0.3, len(hours))
    for i in range(1, len(hours)):
        noise[i] = 0.5 * noise[i - 1] + shocks[i]
    return pd.Series((0.18 + morning + lunch + evening + water_heater) * np.exp(noise), index=hours)


def tariff_tiers(hours: pd.DatetimeIndex, seed: int) -> np.ndarray:
    """Tempo tier (1 to 6) of each hour: one colour per day from 06:00, off-peak from 22:00 to 06:00."""
    local = hours.tz_convert(HOUSEHOLD_TIME)
    tempo_day = (local.tz_localize(None) - timedelta(hours=6)).normalize()
    days = tempo_day.unique()
    colors = np.random.default_rng(seed + 1).choice([0, 1, 2], size=len(days), p=[0.75, 0.17, 0.08])
    color = pd.Series(colors, index=days).loc[tempo_day].to_numpy()
    peak = (local.hour >= 6) & (local.hour < 22)
    return 2 * color + 1 + peak.astype(int)


def meter_readings(consumption: pd.Series, seed: int) -> pd.DataFrame:
    """Cumulative index messages (ts, metric, value): only the tariff in force moves, outages send nothing."""
    tiers = tariff_tiers(consumption.index, seed)
    index_kwh = dict.fromkeys(range(1, 7), START_INDEX_KWH)
    silent = {len(consumption) - before + k for before, length in OUTAGES for k in range(length)}
    readings = []
    for i, (hour, kwh) in enumerate(consumption.items()):
        tier = int(tiers[i])
        for step in range(1, READINGS_PER_HOUR + 1):
            index_kwh[tier] += kwh / READINGS_PER_HOUR
            if i not in silent:
                ts = hour + timedelta(minutes=60 * step / READINGS_PER_HOUR - 1)
                readings.append((ts, f"tier_{tier}_summation_delivered", round(index_kwh[tier], 3)))
    return pd.DataFrame(readings, columns=["ts", "metric", "value"])


def seed_database(conn, end: pd.Timestamp, days: int, seed: int) -> int:
    """Send the readings through the same procedure as the live meter. Refuses a database in use."""
    if conn.execute("SELECT EXISTS (SELECT 1 FROM raw.linky)").fetchone()[0]:
        raise RuntimeError("raw.linky already holds readings: seed an empty database")
    readings = meter_readings(hourly_consumption(end, days, seed), seed)
    with conn.cursor() as cursor:
        cursor.executemany(
            "CALL raw.record_reading(%s, %s, %s)",
            [(r.metric, r.value, r.ts) for r in readings.itertuples()],
        )
    return len(readings)
