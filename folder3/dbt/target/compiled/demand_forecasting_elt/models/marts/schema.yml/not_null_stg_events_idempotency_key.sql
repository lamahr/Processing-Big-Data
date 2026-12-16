
    
    



select idempotency_key
from "demand_dwh"."main"."stg_events"
where idempotency_key is null


