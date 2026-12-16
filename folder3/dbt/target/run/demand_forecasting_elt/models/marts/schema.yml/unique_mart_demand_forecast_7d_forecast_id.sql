
    
    select
      count(*) as failures,
      count(*) != 0 as should_warn,
      count(*) != 0 as should_error
    from (
      
    
  
    
    

select
    forecast_id as unique_field,
    count(*) as n_records

from "demand_dwh"."main"."mart_demand_forecast_7d"
where forecast_id is not null
group by forecast_id
having count(*) > 1



  
  
      
    ) dbt_internal_test