import json
import os
import time
import uuid
import numpy as np
from kafka import KafkaProducer

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")
RATE_PER_SEC = int(os.getenv("RATE_PER_SEC", "120"))

def main():
    producer = None
    while producer is None:
        try:
            producer = KafkaProducer(
                bootstrap_servers=KAFKA_BOOTSTRAP,
                acks="all",
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            )
        except Exception as e:
            print(f"[GENERATOR] Waiting for Kafka ({e})...")
            time.sleep(2)

    rng = np.random.default_rng(100)
    print(f"[GENERATOR] Streaming e-commerce transactions at ~{RATE_PER_SEC} events/sec...")
    step = 0
    sleep_interval = 1.0 / max(RATE_PER_SEC, 1)

    while True:
        step += 1
        now_ts = time.time()
        is_fraud_sim = (step % 25 == 0)
        uid = int(rng.integers(1, 500))
        amt = float(rng.uniform(1800.0, 4200.0)) if is_fraud_sim else float(np.round(rng.lognormal(4.2, 0.65), 2))
        tx = {
            "tx_id": f"tx-{uuid.uuid4().hex[:12]}",
            "user_id": uid,
            "amount": round(amt, 2),
            "event_type": "purchase",
            "event_time": now_ts,
            "ingest_wall_ts": now_ts,
        }
        producer.send("transactions", tx)
        if step % 500 == 0:
            producer.flush()
        time.sleep(sleep_interval)

if __name__ == "__main__":
    main()
