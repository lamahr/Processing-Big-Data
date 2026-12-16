import pandas as pd
import duckdb
from src_pipeline import check_schema_drift, add_idempotency_metadata, split_valid_and_dlq

def make_sample_df():
    return pd.DataFrame([
        {"event_time": "2019-11-01 10:00:00", "event_type": "view", "product_id": 1001, "category_id": 10, "category_code": "electronics.smartphone", "brand": "samsung", "price": 500.0, "user_id": 1, "user_session": "s1"},
        {"event_time": "2019-11-01 10:05:00", "event_type": "purchase", "product_id": 1002, "category_id": 10, "category_code": "electronics.audio", "brand": "apple", "price": 200.0, "user_id": 2, "user_session": "s2"},
    ])

def test_idempotency_key_determinism():
    df = make_sample_df()
    r1 = add_idempotency_metadata(df, "batch_1")
    r2 = add_idempotency_metadata(df, "batch_2")
    assert list(r1["idempotency_key"]) == list(r2["idempotency_key"]), "Ключи идемпотентности должны совпадать при повторном прогоне!"

def test_upsert_no_duplicates_in_duckdb():
    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE events (idempotency_key VARCHAR PRIMARY KEY, price DOUBLE, batch_id VARCHAR)")
    df = add_idempotency_metadata(make_sample_df(), "run_1")[["idempotency_key", "price", "batch_id"]]

    for _ in range(2):  # Двойной прогон
        con.execute("""
            MERGE INTO events t USING df s ON t.idempotency_key = s.idempotency_key
            WHEN MATCHED THEN UPDATE SET batch_id = s.batch_id
            WHEN NOT MATCHED THEN INSERT VALUES (s.idempotency_key, s.price, s.batch_id)
        """)
    cnt = con.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    assert cnt == 2, f"Ожидалось 2 уникальные строки после двойного MERGE, получено {cnt}"

def test_dlq_routing_isolates_bad_rows():
    df = make_sample_df()
    bad_row = df.iloc[0].copy()
    bad_row["price"] = -10.0
    df_mixed = pd.concat([df, pd.DataFrame([bad_row])], ignore_index=True)

    valid_df, dlq_df = split_valid_and_dlq(df_mixed)
    assert len(valid_df) == 2
    assert len(dlq_df) == 1
    assert "invalid_price_le_zero" in dlq_df.iloc[0]["error_reason"]

def test_schema_drift_detection():
    df_ok = make_sample_df()
    ok, _ = check_schema_drift(df_ok)
    assert ok is True

    df_broken = df_ok.drop(columns=["price"])
    ok_b, msg = check_schema_drift(df_broken)
    assert ok_b is False and "price" in msg
