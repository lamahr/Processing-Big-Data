import json
import time
import uuid
import numpy as np
import redis
from kafka import KafkaProducer

KAFKA_BOOTSTRAP = "kafka:9092"
REDIS_HOST = "redis"

def build_features_offline(amounts: list) -> dict:
    return {
        "velocity_1m": float(len(amounts)),
        "avg_amount": float(np.mean(amounts)),
    }

def test_train_serve_feature_consistency():
    producer = KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP,
        acks="all",
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )
    r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)
    test_uid = 999888
    sample_amounts = [100.0, 200.0, 300.0]
    base_ts = time.time()

    for idx, amt in enumerate(sample_amounts):
        producer.send("transactions", {
            "tx_id": f"cons-{uuid.uuid4().hex[:10]}",
            "user_id": test_uid,
            "amount": amt,
            "event_type": "purchase",
            "event_time": base_ts + idx * 0.1,
            "ingest_wall_ts": time.time(),
        })
    producer.flush()
    time.sleep(2.5)

    offline_feats = build_features_offline(sample_amounts)
    online_hash = r.hgetall(f"user_features:{test_uid}")
    assert online_hash, "Online features not found in Redis!"
    online_avg = float(online_hash["avg_amount"])
    online_vel = float(online_hash["velocity_1m"])

    print(f"\n[CONSISTENCY TEST] Offline avg={offline_feats['avg_amount']:.3f} vs Online avg={online_avg:.3f}")
    assert abs(offline_feats["avg_amount"] - online_avg) < 1e-4, "Train/Serve skew detected!"
    assert offline_feats["velocity_1m"] == online_vel

def test_exactly_once_deduplication():
    producer = KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP,
        acks="all",
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )
    r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)
    dup_id = f"dup-{uuid.uuid4().hex[:10]}"
    now_ts = time.time()
    msg = {
        "tx_id": dup_id,
        "user_id": 777111,
        "amount": 250.0,
        "event_type": "purchase",
        "event_time": now_ts,
        "ingest_wall_ts": now_ts,
    }
    for _ in range(3):
        producer.send("transactions", msg)
    producer.flush()
    time.sleep(2.5)

    raw_preds = r.lrange("recent_predictions", 0, -1)
    matches = [json.loads(x) for x in raw_preds if json.loads(x)["tx_id"] == dup_id]
    print(f"\n[EXACTLY-ONCE TEST] Sent 3 duplicates of {dup_id} -> Stored predictions count = {len(matches)}")
    assert len(matches) == 1, f"Duplicate prediction detected: {len(matches)}"
