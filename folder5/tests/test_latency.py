import json
import time
import uuid
import numpy as np
import redis
from kafka import KafkaProducer

KAFKA_BOOTSTRAP = "kafka:9092"
REDIS_HOST = "redis"

def measure_e2e_latencies(n_events: int = 300):
    producer = KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP,
        acks="all",
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )
    r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)

    sent_ids = {}
    for i in range(n_events):
        tx_id = f"bench-{uuid.uuid4().hex[:10]}"
        now_ts = time.time()
        sent_ids[tx_id] = now_ts
        producer.send("transactions", {
            "tx_id": tx_id,
            "user_id": (i % 50) + 1,
            "amount": 120.0 + (i % 40),
            "event_type": "purchase",
            "event_time": now_ts,
            "ingest_wall_ts": now_ts,
        })
    producer.flush()
    time.sleep(3.5)

    raw_preds = r.lrange("recent_predictions", 0, -1)
    latencies = []
    for item in raw_preds:
        rec = json.loads(item)
        if rec["tx_id"] in sent_ids:
            latencies.append(float(rec["e2e_latency_ms"]))
    return latencies

def test_latency_requirement():
    latencies = measure_e2e_latencies(300)
    assert len(latencies) >= 100, f"Недостаточно обработанных тестовых событий: {len(latencies)}"
    p50 = float(np.percentile(latencies, 50))
    p95 = float(np.percentile(latencies, 95))
    p99 = float(np.percentile(latencies, 99))
    print(f"\n[LATENCY TEST] N={len(latencies)} | p50={p50:.2f} ms | p95={p95:.2f} ms | p99={p99:.2f} ms (SLA p95 < 75 ms)")
    assert p95 < 75.0, f"p95={p95:.2f} ms > 75 ms"
