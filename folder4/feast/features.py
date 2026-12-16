from datetime import timedelta
from feast import Entity, FeatureView, Field, FileSource
from feast.types import Float64, Int64, String

product = Entity(
    name="product",
    join_keys=["product_id"],
    description="Идентификатор товара в каталоге e-commerce",
)

product_demand_source = FileSource(
    name="product_demand_source",
    path=r"C:\Users\jacob\Documents\Jupyter Notebooks\feast\data\product_demand_features.parquet",
    timestamp_field="event_timestamp",
    created_timestamp_column="created_timestamp",
)

product_demand_fv = FeatureView(
    name="product_demand_features",
    entities=[product],
    ttl=timedelta(days=7),
    schema=[
        Field(name="top_category", dtype=String),
        Field(name="price_tier", dtype=String),
        Field(name="base_price", dtype=Float64),
        Field(name="cat_code_id", dtype=Int64),
        Field(name="lag_1d", dtype=Float64),
        Field(name="lag_2d", dtype=Float64),
        Field(name="lag_7d", dtype=Float64),
        Field(name="rolling_mean_3d", dtype=Float64),
        Field(name="rolling_mean_7d", dtype=Float64),
        Field(name="rolling_std_7d", dtype=Float64),
    ],
    online=True,
    source=product_demand_source,
    tags={"team": "demand_forecasting", "scenario": "3"},
)
