
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select predicted_purchases_qty
from "demand_dwh"."main"."mart_demand_forecast_7d"
where predicted_purchases_qty is null



  
  
      
    ) dbt_internal_test