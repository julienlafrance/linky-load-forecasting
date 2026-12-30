-- Store one meter message, and keep the latest index of the hour for its tariff.
CREATE PROCEDURE raw.record_reading(p_metric TEXT, p_value DOUBLE PRECISION, p_ts TIMESTAMPTZ DEFAULT now())
LANGUAGE plpgsql AS $$
DECLARE
    v_tier INT := substring(p_metric FROM 'tier_([1-6])_summation_delivered')::INT;
BEGIN
    INSERT INTO raw.linky (ts, metric, value) VALUES (p_ts, p_metric, p_value);
    IF v_tier IS NULL THEN
        RETURN;
    END IF;
    INSERT INTO silver.meter_index AS m (hour, tier, index_kwh, measured_at)
    VALUES (date_trunc('hour', p_ts), v_tier, p_value, p_ts)
    ON CONFLICT (hour, tier) DO UPDATE
        SET index_kwh = EXCLUDED.index_kwh, measured_at = EXCLUDED.measured_at
        WHERE EXCLUDED.measured_at > m.measured_at;
END;
$$;

-- Consumption of an hour = its last index minus the previous index of the same tariff.
--
-- An index that goes backwards (a corrected reading) counts as zero, as does the very first index.
-- After an outage, the first index of each tariff carries all the energy that tariff used meanwhile;
-- for the tariff not in force this can come hours later. Such rows are kept but marked unreliable.
-- The current hour is left out until it is over: the model must never see a partial hour.
-- The refresh restarts three hours before the last stored hour, to pick up late readings.
CREATE PROCEDURE gold.refresh_hourly_consumption(p_as_of TIMESTAMPTZ DEFAULT now())
LANGUAGE sql AS $$
    WITH hours AS (
        -- Consecutive hours share the same run number; a silent hour starts a new run.
        SELECT hour, extract(epoch FROM hour) / 3600 - row_number() OVER (ORDER BY hour) AS run
        FROM (SELECT DISTINCT hour FROM silver.meter_index) AS seen
    ), indexes AS (
        SELECT hour, tier, index_kwh,
               lag(index_kwh) OVER per_tier AS previous_kwh,
               run = lag(run) OVER per_tier AS same_run
        FROM silver.meter_index JOIN hours USING (hour)
        WINDOW per_tier AS (PARTITION BY tier ORDER BY hour)
    )
    INSERT INTO gold.hourly_consumption AS g (hour, tier, consumption_kwh, index_kwh, reliable)
    SELECT hour, tier, coalesce(greatest(index_kwh - previous_kwh, 0), 0), index_kwh,
           coalesce(same_run, FALSE)
    FROM indexes
    WHERE hour < date_trunc('hour', p_as_of)
      AND hour >= coalesce(
          (SELECT max(hour) - INTERVAL '3 hours' FROM gold.hourly_consumption), '-infinity')
    ON CONFLICT (hour, tier) DO UPDATE
        SET consumption_kwh = EXCLUDED.consumption_kwh,
            index_kwh = EXCLUDED.index_kwh,
            reliable = EXCLUDED.reliable;
$$;
