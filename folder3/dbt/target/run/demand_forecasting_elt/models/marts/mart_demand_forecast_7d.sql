
    

    create  table
      "demand_dwh"."main"."mart_demand_forecast_7d__dbt_tmp"
  
    
    as (
      

WITH latest_stats AS (
    SELECT
        cat_level_1,
        MAX(event_date) AS last_fact_date,
        AVG(purchases_cnt) AS avg_daily_purchases,
        AVG(daily_revenue_usd) AS avg_daily_revenue,
        AVG(weather_demand_factor) AS avg_weather_mult,
        AVG(holiday_demand_factor) AS avg_holiday_mult
    FROM "demand_dwh"."main"."fct_daily_demand"
    GROUP BY cat_level_1
),
horizon AS (
    SELECT UNNEST([1, 2, 3, 4, 5, 6, 7]) AS forecast_day_offset
)
SELECT
    MD5(s.cat_level_1 || '_' || CAST(h.forecast_day_offset AS VARCHAR)) AS forecast_id,
    s.cat_level_1,
    s.last_fact_date + CAST(h.forecast_day_offset AS INTEGER) AS forecast_date,
    h.forecast_day_offset AS horizon_day,
    ROUND(s.avg_daily_purchases * s.avg_weather_mult * (1.0 + 0.015 * h.forecast_day_offset), 1) AS predicted_purchases_qty,
    ROUND(s.avg_daily_revenue * s.avg_weather_mult * (1.0 + 0.015 * h.forecast_day_offset), 2) AS predicted_revenue_usd,
    'active_dbt_model' AS forecast_source
FROM latest_stats s
CROSS JOIN horizon h
    );
    
  