import os
import time
from pathlib import Path
from typing import List, Optional

import mlflow
import mlflow.pyfunc
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from feast import FeatureStore
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
WORK_DIR = BASE_DIR / "lab4_work"
FEAST_DIR = BASE_DIR / "feast"
MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI", f"sqlite:///{(WORK_DIR / 'mlflow.db').resolve()}")

FEATURE_COLS = [
    "base_price", "cat_code_id", "day_of_week", "is_weekend",
    "is_promo_event", "avg_temp_c", "lag_1d", "lag_2d", "lag_7d",
    "rolling_mean_3d", "rolling_mean_7d", "rolling_std_7d"
]
FS_FEATURE_REFS = [
    "product_demand_features:base_price",
    "product_demand_features:cat_code_id",
    "product_demand_features:lag_1d",
    "product_demand_features:lag_2d",
    "product_demand_features:lag_7d",
    "product_demand_features:rolling_mean_3d",
    "product_demand_features:rolling_mean_7d",
    "product_demand_features:rolling_std_7d",
]

app = FastAPI(title="Demand Forecasting Production API", version="2.0.0")

_store: Optional[FeatureStore] = None
_model = None

def get_resources():
    global _store, _model
    if _store is None:
        _store = FeatureStore(repo_path=str(FEAST_DIR))
    if _model is None:
        mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
        _model = mlflow.pyfunc.load_model("models:/DemandForecastModel@production")
        try:
            _model._model_impl.sklearn_model.named_steps["regressor"].n_jobs = 1
        except Exception:
            pass
    return _store, _model

class DemandRequest(BaseModel):
    product_id: int = Field(..., gt=0, description="ID товара")
    day_of_week: int = Field(2, ge=0, le=6, description="День недели (0-6)")
    is_weekend: int = Field(0, ge=0, le=1, description="Флаг выходного дня")
    is_promo_event: int = Field(0, ge=0, le=1, description="Флаг промо-акции")
    avg_temp_c: float = Field(2.5, ge=-50.0, le=50.0, description="Прогноз температуры, °C")

class DemandResponse(BaseModel):
    product_id: int
    predicted_demand: float
    model_version: str
    latency_ms: float
    source: str

@app.get("/health")
def health():
    return {"status": "ok", "model": "DemandForecastModel@production"}

@app.post("/predict", response_model=DemandResponse)
def predict(req: DemandRequest):
    t0 = time.perf_counter()
    store, model = get_resources()

    online_res = store.get_online_features(
        features=FS_FEATURE_REFS,
        entity_rows=[{"product_id": int(req.product_id)}],
    ).to_dict()

    if online_res["lag_1d"][0] is None:
        raise HTTPException(status_code=404, detail=f"Product {req.product_id} not found in Online Feature Store")

    row_dict = {
        "base_price": float(online_res["base_price"][0]),
        "cat_code_id": int(online_res["cat_code_id"][0]),
        "day_of_week": int(req.day_of_week),
        "is_weekend": int(req.is_weekend),
        "is_promo_event": int(req.is_promo_event),
        "avg_temp_c": float(req.avg_temp_c),
        "lag_1d": float(online_res["lag_1d"][0]),
        "lag_2d": float(online_res["lag_2d"][0]),
        "lag_7d": float(online_res["lag_7d"][0]),
        "rolling_mean_3d": float(online_res["rolling_mean_3d"][0]),
        "rolling_mean_7d": float(online_res["rolling_mean_7d"][0]),
        "rolling_std_7d": float(online_res["rolling_std_7d"][0]),
    }
    X_in = pd.DataFrame([row_dict])[FEATURE_COLS]
    pred_qty = float(np.maximum(1.0, np.expm1(model.predict(X_in)[0])))
    latency_ms = (time.perf_counter() - t0) * 1000.0

    return DemandResponse(
        product_id=req.product_id,
        predicted_demand=round(pred_qty, 3),
        model_version="DemandForecastModel@production",
        latency_ms=round(latency_ms, 3),
        source="feast_online_store",
    )
