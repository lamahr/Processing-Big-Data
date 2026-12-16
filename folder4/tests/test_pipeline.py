from pathlib import Path
import importlib.util
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent

def test_feast_online_offline_consistency():
    from feast import FeatureStore
    store = FeatureStore(repo_path=str(BASE_DIR / "feast"))
    parquet_path = BASE_DIR / "feast" / "data" / "product_demand_features.parquet"
    df = pd.read_parquet(parquet_path)
    latest_ts = df["event_timestamp"].max()
    snap = df[df["event_timestamp"] == latest_ts].head(5)

    refs = [
        "product_demand_features:base_price",
        "product_demand_features:lag_1d",
        "product_demand_features:rolling_mean_7d",
    ]
    for _, row in snap.iterrows():
        res = store.get_online_features(
            features=refs,
            entity_rows=[{"product_id": int(row["product_id"])}],
        ).to_dict()
        assert np.isclose(float(res["base_price"][0]), float(row["base_price"]))
        assert np.isclose(float(res["lag_1d"][0]), float(row["lag_1d"]))
        assert np.isclose(float(res["rolling_mean_7d"][0]), float(row["rolling_mean_7d"]))

def test_fastapi_predict_and_validation():
    spec = importlib.util.spec_from_file_location("api_main", BASE_DIR / "api" / "main.py")
    api_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api_mod)
    client = TestClient(api_mod.app)

    assert client.get("/health").status_code == 200
    assert client.post("/predict", json={"product_id": -10}).status_code == 422
    assert client.post("/predict", json={"product_id": 999999999}).status_code == 404

    df = pd.read_parquet(BASE_DIR / "feast" / "data" / "product_demand_features.parquet")
    valid_pid = int(df["product_id"].iloc[0])
    resp = client.post("/predict", json={"product_id": valid_pid, "day_of_week": 3, "is_weekend": 0, "is_promo_event": 0, "avg_temp_c": 2.0})
    assert resp.status_code == 200
    body = resp.json()
    assert body["predicted_demand"] >= 1.0
    assert body["latency_ms"] < 200.0

def test_drift_detection_psi():
    spec = importlib.util.spec_from_file_location("drift_detection", BASE_DIR / "monitoring" / "drift_detection.py")
    mon_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mon_mod)

    rng = np.random.default_rng(42)
    ref = pd.DataFrame({"x": rng.normal(10, 2, 500)})
    same = pd.DataFrame({"x": rng.normal(10, 2, 500)})
    shifted = pd.DataFrame({"x": rng.normal(25, 3, 500)})

    rep_ok = mon_mod.monitor_dataframe_drift(ref, same, ["x"], psi_threshold=0.2)
    rep_drift = mon_mod.monitor_dataframe_drift(ref, shifted, ["x"], psi_threshold=0.2)
    assert rep_ok["drift_detected"] is False
    assert rep_drift["drift_detected"] is True
