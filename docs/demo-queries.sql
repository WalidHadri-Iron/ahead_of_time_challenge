-- GridFlex: live ClickHouse demo queries. Each statement runs on its own (read-only).

-- 1. Scale: rows, series, time span and compressed size of every data table, in one query
SELECT t.table_name, t.rows, t.series, t.first_hour_utc, t.last_hour_utc, s.on_disk
FROM (
    SELECT 'prices_hourly' AS table_name, count() AS rows, uniqExact(zone) AS series,
           min(ts) AS first_hour_utc, max(ts) AS last_hour_utc
    FROM prices_hourly FINAL
    UNION ALL
    SELECT 'grid_hourly', count(),
           (countIf(co2 IS NOT NULL) > 0) + (countIf(load_mw IS NOT NULL) > 0)
               + (countIf(load_fc_j1_mw IS NOT NULL) > 0),
           min(ts), max(ts)
    FROM grid_hourly FINAL
    UNION ALL
    SELECT 'forecasts', count(), uniqExact(series), min(ts), max(ts) FROM forecasts
) AS t
LEFT JOIN (
    SELECT table AS table_name, formatReadableSize(sum(data_compressed_bytes)) AS on_disk
    FROM system.parts
    WHERE active AND database = currentDatabase()
    GROUP BY table
) AS s USING table_name
ORDER BY t.rows DESC;

-- 2. Stored forecasts: runs kept per zone, and the latest Timestral run's horizon, quantiles and cheapest hour
WITH runs AS (
    SELECT series, forecast_id, any(model) AS model, min(created_at) AS created_at,
           min(ts) AS first_hour, uniqExact(ts) AS hours, uniqExact(quantile) AS quantiles,
           avgIf(value, abs(quantile - 0.5) < 1e-4) AS p50_mean,
           argMinIf(ts, value, abs(quantile - 0.5) < 1e-4) AS cheapest_hour
    FROM forecasts
    WHERE startsWith(series, 'price:')
    GROUP BY series, forecast_id
)
SELECT substring(series, 7) AS zone,
       count() AS runs_stored,
       argMax(forecast_id, created_at) AS latest_forecast_id,
       argMax(model, created_at) AS model,
       toTimeZone(argMax(first_hour, created_at), 'Europe/Paris') AS forecast_from_paris,
       argMax(hours, created_at) AS hours,
       argMax(quantiles, created_at) AS quantiles,
       round(argMax(p50_mean, created_at), 1) AS p50_mean_eur_mwh,
       toTimeZone(argMax(cheapest_hour, created_at), 'Europe/Paris') AS cheapest_p50_hour_paris
FROM runs
GROUP BY series
ORDER BY zone;

-- 3. Forecast vs actual, scored in SQL by the forecast_accuracy view (rows appear once forecast hours clear)
SELECT substring(series, 7) AS zone,
       count() AS forecasts_scored,
       sum(hours_scored) AS total_hours_scored,
       round(sum(mae_eur_mwh * hours_scored) / sum(hours_scored), 1) AS zone_mae_eur_mwh,
       round(sum(p10_p90_coverage * hours_scored) / sum(hours_scored), 2) AS zone_p10_p90_coverage,
       any(model) AS any_model
FROM forecast_accuracy
GROUP BY series
ORDER BY zone_mae_eur_mwh;

-- 4. Per-zone day-ahead prices since 1 Jan 2026: level, extremes, negative hours and the daily spread load shifting captures
SELECT zone,
       count() AS days,
       sum(hours) AS total_hours,
       round(sum(total) / sum(hours), 1) AS avg_eur_mwh,
       round(min(lo), 1) AS min_eur_mwh,
       round(max(hi), 1) AS max_eur_mwh,
       sum(negative) AS negative_hours,
       round(avg(hi - lo), 1) AS avg_daily_spread,
       round(quantile(0.9)(hi - lo), 1) AS p90_daily_spread
FROM (
    SELECT zone, toDate(ts, 'Europe/Paris') AS day, count() AS hours, sum(price) AS total,
           toFloat64(min(price)) AS lo, toFloat64(max(price)) AS hi, countIf(price < 0) AS negative
    FROM prices_hourly FINAL
    GROUP BY zone, day
    HAVING hours >= 23
)
GROUP BY zone
ORDER BY avg_daily_spread DESC;
