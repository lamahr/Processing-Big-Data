
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select forecast_id
from "demand_dwh"."main"."mart_demand_forecast_7d"
where forecast_id is null



  
  
      
    ) dbt_internal_test