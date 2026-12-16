
  
  create view "demand_dwh"."main"."stg_events__dbt_tmp" as (
    

SELECT
    idempotency_key,
    event_time,
    event_date,
    event_type,
    product_id,
    category_id,
    
    COALESCE(NULLIF(SPLIT_PART(category_code, '.', 1), ''), 'unknown')
 AS cat_level_1,
    COALESCE(NULLIF(LOWER(brand), ''), 'unknown') AS brand,
    price,
    user_id,
    user_session,
    batch_id
FROM raw_events
WHERE price > 0
  );
