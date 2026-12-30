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

CREATE PROCEDURE gold.refresh_hourly_consumption(p_as_of TIMESTAMPTZ DEFAULT now())
LANGUAGE sql AS $$
    DELETE FROM gold.hourly_consumption WHERE hour >= p_as_of - INTERVAL '3 hours';
    INSERT INTO gold.hourly_consumption (hour, tier, consumption_kwh, index_kwh)
    SELECT hour, tier, max(index_kwh) - min(index_kwh), max(index_kwh)
    FROM silver.meter_index
    WHERE hour >= p_as_of - INTERVAL '3 hours'
    GROUP BY hour, tier;
$$;
