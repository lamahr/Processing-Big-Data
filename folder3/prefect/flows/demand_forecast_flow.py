from prefect import flow, task
from src_pipeline import check_schema_drift, add_idempotency_metadata, split_valid_and_dlq

@task(retries=3, retry_delay_seconds=[5, 15, 45])
def extract_task(path: str):
    import pandas as pd
    return pd.read_csv(path, nrows=100_000)

@flow(name="daily_demand_forecast_pipeline")
def run_pipeline(path: str = "2019-Nov.csv"):
    df = extract_task(path)
    ok, msg = check_schema_drift(df)
    if not ok:
        raise ValueError(msg)
    valid_df, dlq_df = split_valid_and_dlq(df)
    return add_idempotency_metadata(valid_df, "scheduled_daily_batch")

if __name__ == "__main__":
    run_pipeline()
