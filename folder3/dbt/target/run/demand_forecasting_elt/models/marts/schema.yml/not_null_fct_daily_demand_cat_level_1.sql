
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    



select cat_level_1
from "demand_dwh"."main"."fct_daily_demand"
where cat_level_1 is null



  
  
      
    ) dbt_internal_test