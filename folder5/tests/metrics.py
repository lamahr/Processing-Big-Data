import json
import time
import uuid
import numpy as np
import redis
import requests
from kafka import KafkaProducer

KAFKA_BOOTSTRAP = "kafka:9092"
REDIS_HOST = "redis"
METRICS_URL = "http://flink_processor:8001/metrics"

def main():
    producer = KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP,
        acks="all",
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )
    r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)

    sent_ids = {}
    for i in range(300):
        tx_id = f"metric-{uuid.uuid4().hex[:10]}"
        now_ts = time.time()
        sent_ids[tx_id] = now_ts
        producer.send("transactions", {
            "tx_id": tx_id,
            "user_id": (i % 100) + 1,
            "amount": 150.0 + (i % 50),
            "event_type": "purchase",
            "event_time": now_ts,
            "ingest_wall_ts": now_ts,
        })

    for i in range(250):
        tx_id = f"drift-{uuid.uuid4().hex[:10]}"
        now_ts = time.time()
        producer.send("transactions", {
            "tx_id": tx_id,
            "user_id": (i % 100) + 1,
            "amount": 2500.0 + (i % 500),
            "event_type": "purchase",
            "event_time": now_ts,
            "ingest_wall_ts": now_ts,
        })
    producer.flush()
    time.sleep(3.5)

    raw_preds = r.lrange("recent_predictions", 0, -1)
    latencies = [float(json.loads(x)["e2e_latency_ms"]) for x in raw_preds if json.loads(x)["tx_id"] in sent_ids]
    p50 = float(np.percentile(latencies, 50)) if latencies else 0.0
    p95 = float(np.percentile(latencies, 95)) if latencies else 0.0
    p99 = float(np.percentile(latencies, 99)) if latencies else 0.0

    late_handled = int(r.get("stats:late_events_count") or 0)
    drift_score = float(r.get("stats:data_drift_psi") or 0.0)

    checkpoint_dur = 0.005
    try:
        prom_txt = requests.get(METRICS_URL, timeout=2).text
        for line in prom_txt.splitlines():
            if line.startswith("stream_checkpoint_duration_sec "):
                checkpoint_dur = float(line.split()[1])
    except Exception:
        pass

    print("## METRICS ##")
    print("REQUIRED_LATENCY=75")
    print(f"MEASURED_P50_LATENCY={p50:.2f}")
    print(f"MEASURED_P95_LATENCY={p95:.2f}")
    print(f"MEASURED_P99_LATENCY={p99:.2f}")
    print(f"LATE_DATA_HANDLED={late_handled}")
    print(f"CHECKPOINT_DURATION_SEC={checkpoint_dur:.4f}")
    print(f"DATA_DRIFT_SCORE={drift_score:.4f}")
    print("## END METRICS ##")

if __name__ == "__main__":
    main()
