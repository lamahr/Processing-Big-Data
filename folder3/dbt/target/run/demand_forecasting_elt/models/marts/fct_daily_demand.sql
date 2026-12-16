
    

    create  table
      "demand_dwh"."main"."fct_daily_demand__dbt_tmp"
  
    
    as (
      

WITH daily_agg AS (
    SELECT
        event_date,
        cat_level_1,
        COUNT(*) AS total_events,
        SUM(CASE WHEN event_type = 'view' THEN 1 ELSE 0 END) AS views_cnt,
        SUM(CASE WHEN event_type = 'cart' THEN 1 ELSE 0 END) AS carts_cnt,
        SUM(CASE WHEN event_type = 'purchase' THEN 1 ELSE 0 END) AS purchases_cnt,
        ROUND(SUM(CASE WHEN event_type = 'purchase' THEN price ELSE 0 END), 2) AS daily_revenue_usd
    FROM "demand_dwh"."main"."stg_events"
    GROUP BY event_date, cat_level_1
)
SELECT
    d.event_date,
    d.cat_level_1,
    d.total_events,
    d.views_cnt,
    d.carts_cnt,
    d.purchases_cnt,
    d.daily_revenue_usd,
    COALESCE(w.avg_temp_c, 0.0) AS avg_temp_c,
    COALESCE(w.weather_demand_factor, 1.0) AS weather_demand_factor,
    COALESCE(h.promo_event, 'Обычный день') AS promo_event,
    COALESCE(h.holiday_demand_factor, 1.0) AS holiday_demand_factor
FROM daily_agg d
LEFT JOIN ext_weather w ON d.event_date = w.calendar_date
LEFT JOIN ext_holidays h ON d.event_date = h.calendar_date
    );
    
  