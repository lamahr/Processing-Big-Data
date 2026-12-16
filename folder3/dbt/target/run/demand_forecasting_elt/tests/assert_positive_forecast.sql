
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  -- Кастомный тест DBT: прогноз спроса и выручки не может быть отрицательным
SELECT *
FROM "demand_dwh"."main"."mart_demand_forecast_7d"
WHERE predicted_purchases_qty < 0 OR predicted_revenue_usd < 0
  
  
      
    ) dbt_internal_test