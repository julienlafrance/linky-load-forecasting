-- raw: what the meter sent.  silver: one meter index per hour and tariff.  gold: consumption and forecasts.
CREATE SCHEMA raw;
CREATE SCHEMA silver;
CREATE SCHEMA gold;

CREATE TABLE raw.linky (
    ts     TIMESTAMPTZ NOT NULL DEFAULT now(),
    metric TEXT NOT NULL,
    value  DOUBLE PRECISION NOT NULL
);
CREATE INDEX linky_metric_ts ON raw.linky (metric, ts DESC);

-- The Tempo contract has six prices: three day colours, each with off-peak (HC) and peak (HP) hours.
CREATE TABLE silver.tariff (
    tier   INT PRIMARY KEY,
    color  TEXT NOT NULL,
    period TEXT NOT NULL
);
INSERT INTO silver.tariff VALUES
    (1, 'blue', 'HC'), (2, 'blue', 'HP'),
    (3, 'white', 'HC'), (4, 'white', 'HP'),
    (5, 'red', 'HC'), (6, 'red', 'HP');

CREATE TABLE silver.meter_index (
    hour        TIMESTAMPTZ NOT NULL,
    tier        INT NOT NULL REFERENCES silver.tariff,
    index_kwh   DOUBLE PRECISION NOT NULL,
    measured_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (hour, tier)
);

CREATE TABLE gold.hourly_consumption (
    hour            TIMESTAMPTZ NOT NULL,
    tier            INT NOT NULL REFERENCES silver.tariff,
    consumption_kwh DOUBLE PRECISION NOT NULL,
    index_kwh       DOUBLE PRECISION NOT NULL,
    -- False when consumption_kwh may cover more than this hour: see gold.refresh_hourly_consumption.
    reliable        BOOLEAN NOT NULL,
    PRIMARY KEY (hour, tier)
);

CREATE TABLE gold.forecast (
    issued_at     TIMESTAMPTZ NOT NULL,
    hour          TIMESTAMPTZ NOT NULL,
    predicted_kwh DOUBLE PRECISION NOT NULL,
    lower_kwh     DOUBLE PRECISION NOT NULL,
    upper_kwh     DOUBLE PRECISION NOT NULL,
    model         TEXT NOT NULL,
    PRIMARY KEY (issued_at, hour)
);

CREATE TABLE gold.forecast_score (
    issued_at    TIMESTAMPTZ PRIMARY KEY,
    scored_at    TIMESTAMPTZ NOT NULL,
    mae_kwh      DOUBLE PRECISION NOT NULL,
    rmse_kwh     DOUBLE PRECISION NOT NULL,
    coverage_80  DOUBLE PRECISION NOT NULL,
    scored_hours INT NOT NULL
);

CREATE TABLE gold.drift_check (
    checked_at   TIMESTAMPTZ PRIMARY KEY,
    ks_statistic DOUBLE PRECISION NOT NULL,
    p_value      DOUBLE PRECISION NOT NULL,
    drift        BOOLEAN NOT NULL
);
