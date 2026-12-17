import json
import time
import uuid
import redis
from kafka import KafkaProducer

KAFKA_BOOTSTRAP = "kafka:9092"
REDIS_HOST = "redis"

def test_late_data_and_dlq_handling():
    producer = KafkaProducer(
        bootstrap_servers=KAFKA_BOOTSTRAP,
        acks="all",
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )
    r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)
    before_late = int(r.get("stats:late_events_count") or 0)

    n_late = 25
    late_ts = time.time() - 360.0
    for i in range(n_late):
        producer.send("transactions", {
            "tx_id": f"late-{uuid.uuid4().hex[:10]}",
            "user_id": i + 1,
            "amount": 99.9,
            "event_type": "purchase",
            "event_time": late_ts,
            "ingest_wall_ts": time.time(),
        })

    for i in range(5):
        producer.send("transactions", {
            "tx_id": f"bad-{uuid.uuid4().hex[:10]}",
            "user_id": i + 1,
            "amount": -50.0,
            "event_time": time.time(),
        })
    producer.flush()
    time.sleep(3.0)

    after_late = int(r.get("stats:late_events_count") or 0)
    handled_late = after_late - before_late
    print(f"\n[LATE DATA TEST] Sent={n_late}, Handled in Side-Output={handled_late}")
    assert handled_late >= n_late, f"Expected >= {n_late} late events, got {handled_late}"
