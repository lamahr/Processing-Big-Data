-- Кастомный тест DBT: прогноз спроса и выручки не может быть отрицательным
SELECT *
FROM "demand_dwh"."main"."mart_demand_forecast_7d"
WHERE predicted_purchases_qty < 0 OR predicted_revenue_usd < 0