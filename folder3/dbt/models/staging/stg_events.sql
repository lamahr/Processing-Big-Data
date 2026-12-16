{{ config(materialized='view') }}

SELECT
    idempotency_key,
    event_time,
    event_date,
    event_type,
    product_id,
    category_id,
    {{ extract_root_category('category_code') }} AS cat_level_1,
    COALESCE(NULLIF(LOWER(brand), ''), 'unknown') AS brand,
    price,
    user_id,
    user_session,
    batch_id
FROM raw_events
WHERE price > 0
