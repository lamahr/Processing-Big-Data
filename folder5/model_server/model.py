import time
from pathlib import Path
from typing import List
import numpy as np
import onnxruntime as ort
from fastapi import FastAPI
from fastapi.responses import Response
from pydantic import BaseModel
from prometheus_client import Histogram, Counter, generate_latest, CONTENT_TYPE_LATEST
from sklearn.ensemble import RandomForestClassifier
from skl2onnx import convert_sklearn
from skl2onnx.common.data_types import FloatTensorType

MODEL_DIR = Path("/app/models")
MODEL_DIR.mkdir(parents=True, exist_ok=True)
ONNX_PATH = MODEL_DIR / "fraud_model.onnx"
MODEL_VERSION = "fraud_rf_onnx:v1.0"

INFERENCE_LATENCY = Histogram(
    "ml_inference_latency_ms", "ONNX model inference latency in ms",
    buckets=[0.5, 1, 2, 5, 10, 20, 40, 75, 150]
)
PREDICTIONS_TOTAL = Counter("ml_predictions_total", "Total fraud predictions", ["decision"])

def build_features_vector(amount: float, velocity_1m: float, avg_amount: float, amount_ratio: float, is_night: float) -> List[float]:
    return [
        float(amount),
        float(velocity_1m),
        float(avg_amount),
        float(amount_ratio),
        float(is_night),
    ]

def train_and_export_onnx():
    rng = np.random.default_rng(42)
    n_norm = 4000
    norm_amount = rng.lognormal(mean=4.2, sigma=0.7, size=n_norm)
    norm_vel = rng.integers(1, 4, size=n_norm).astype(float)
    norm_avg = norm_amount * rng.uniform(0.85, 1.15, size=n_norm)
    norm_ratio = norm_amount / np.maximum(norm_avg, 1.0)
    norm_night = rng.choice([0.0, 1.0], p=[0.85, 0.15], size=n_norm)
    X_norm = np.column_stack([norm_amount, norm_vel, norm_avg, norm_ratio, norm_night])
    y_norm = np.zeros(n_norm, dtype=np.int64)

    n_fraud = 600
    fraud_amount = rng.uniform(800.0, 4500.0, size=n_fraud)
    fraud_vel = rng.integers(5, 15, size=n_fraud).astype(float)
    fraud_avg = rng.uniform(40.0, 180.0, size=n_fraud)
    fraud_ratio = fraud_amount / fraud_avg
    fraud_night = rng.choice([0.0, 1.0], p=[0.35, 0.65], size=n_fraud)
    X_fraud = np.column_stack([fraud_amount, fraud_vel, fraud_avg, fraud_ratio, fraud_night])
    y_fraud = np.ones(n_fraud, dtype=np.int64)

    X = np.vstack([X_norm, X_fraud]).astype(np.float32)
    y = np.concatenate([y_norm, y_fraud])

    clf = RandomForestClassifier(n_estimators=40, max_depth=6, random_state=42, n_jobs=1)
    clf.fit(X, y)

    initial_type = [("float_input", FloatTensorType([None, 5]))]
    onnx_model = convert_sklearn(clf, initial_types=initial_type, options={id(clf): {"zipmap": False}})
    with open(ONNX_PATH, "wb") as f:
        f.write(onnx_model.SerializeToString())

if not ONNX_PATH.exists():
    train_and_export_onnx()

ort_session = ort.InferenceSession(str(ONNX_PATH), providers=["CPUExecutionProvider"])
input_name = ort_session.get_inputs()[0].name

app = FastAPI(title="Fraud Detection ONNX Model Server", version="1.0.0")

class ScoreRequest(BaseModel):
    tx_id: str
    user_id: int
    amount: float
    velocity_1m: float
    avg_amount: float
    amount_ratio: float
    is_night: float = 0.0

class BatchScoreRequest(BaseModel):
    items: List[ScoreRequest]

@app.get("/health")
def health():
    return {"status": "ok", "model_version": MODEL_VERSION, "runtime": "onnxruntime"}

@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

@app.post("/predict")
def predict(req: ScoreRequest):
    t0 = time.perf_counter()
    vec = build_features_vector(req.amount, req.velocity_1m, req.avg_amount, req.amount_ratio, req.is_night)
    inp = np.array([vec], dtype=np.float32)
    outputs = ort_session.run(None, {input_name: inp})
    probs = outputs[1][0]
    fraud_prob = float(probs[1])
    rule_flag = (req.amount > 1500.0 and req.velocity_1m >= 5) or (req.amount_ratio > 8.0)
    is_fraud = bool(fraud_prob > 0.75 or rule_flag)
    decision = "FRAUD" if is_fraud else "LEGIT"
    lat_ms = (time.perf_counter() - t0) * 1000.0
    INFERENCE_LATENCY.observe(lat_ms)
    PREDICTIONS_TOTAL.labels(decision=decision).inc()
    return {
        "tx_id": req.tx_id,
        "user_id": req.user_id,
        "fraud_prob": round(fraud_prob, 4),
        "is_fraud": is_fraud,
        "model_version": MODEL_VERSION,
        "inference_ms": round(lat_ms, 3),
    }

@app.post("/predict_batch")
def predict_batch(req: BatchScoreRequest):
    if not req.items:
        return {"results": []}
    t0 = time.perf_counter()
    mat = np.array([
        build_features_vector(i.amount, i.velocity_1m, i.avg_amount, i.amount_ratio, i.is_night)
        for i in req.items
    ], dtype=np.float32)
    outputs = ort_session.run(None, {input_name: mat})
    probs = outputs[1]
    lat_ms = (time.perf_counter() - t0) * 1000.0
    results = []
    for idx, item in enumerate(req.items):
        fp = float(probs[idx][1])
        rule_flag = (item.amount > 1500.0 and item.velocity_1m >= 5) or (item.amount_ratio > 8.0)
        is_fraud = bool(fp > 0.75 or rule_flag)
        decision = "FRAUD" if is_fraud else "LEGIT"
        PREDICTIONS_TOTAL.labels(decision=decision).inc()
        results.append({
            "tx_id": item.tx_id,
            "user_id": item.user_id,
            "fraud_prob": round(fp, 4),
            "is_fraud": is_fraud,
            "model_version": MODEL_VERSION,
            "inference_ms": round(lat_ms / len(req.items), 3),
        })
    INFERENCE_LATENCY.observe(lat_ms)
    return {"results": results}
