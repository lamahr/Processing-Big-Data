import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import redis
import requests
from kafka import KafkaConsumer, KafkaProducer
from prometheus_client import Counter, Gauge, Histogram, start_http_server

KAFKA_BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP", "kafka:9092")
REDIS_HOST = os.getenv("REDIS_HOST", "redis")
MODEL_URL = os.getenv("MODEL_URL", "http://model_server:8000")
STATE_DIR = Path("/app/state")
STATE_DIR.mkdir(parents=True, exist_ok=True)
CHECKPOINT_FILE = STATE_DIR / "checkpoint_state.json"

ALLOWED_LATENESS_SEC = 300.0
WATERMARK_DELAY_SEC = 5.0
STATE_TTL_SEC = 86400

EVENTS_PROCESSED = Counter("stream_events_processed_total", "Total processed events")
LATE_EVENTS_TOTAL = Counter("stream_late_events_total", "Total late-arriving events routed to side output")
DLQ_EVENTS_TOTAL = Counter("stream_dlq_events_total", "Total invalid events routed to DLQ")
FRAUD_ALERTS_TOTAL = Counter("stream_fraud_alerts_total", "Total fraud alerts emitted")
E2E_LATENCY_MS = Histogram(
    "stream_e2e_latency_ms", "End-to-end processing latency in ms",
    buckets=[1, 3, 5, 10, 15, 25, 40, 60, 75, 100, 200]
)
DATA_DRIFT_PSI = Gauge("stream_data_drift_psi", "Current PSI drift score on transaction amount")
CHECKPOINT_DURATION_SEC = Gauge("stream_checkpoint_duration_sec", "Last checkpoint duration in seconds")
STATE_SIZE_KEYS = Gauge("stream_state_keys_count", "Active user keys in state store")

def compute_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    if len(expected) < 20 or len(actual) < 20:
        return 0.0
    breakpoints = np.quantile(expected, np.linspace(0, 1, bins + 1))
    breakpoints = np.unique(breakpoints)
    if len(breakpoints) < 3:
        return 0.0
    e = np.histogram(expected, breakpoints)[0] / len(expected)
    a = np.histogram(actual, breakpoints)[0] / len(actual)
    e, a = np.clip(e, 1e-6, None), np.clip(a, 1e-6, None)
    return float(np.sum((a - e) * np.log(a / e)))

class StreamProcessor:
    def __init__(self):
        self.r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)
        self.http = requests.Session()
        self.max_event_ts = 0.0
        self.processed_tx_ids = set()
        self.user_windows = {}
        self.reference_amounts = []
        self.current_amounts = []
        self.last_checkpoint_ts = time.time()
        self.restore_from_checkpoint()

    def restore_from_checkpoint(self):
        if CHECKPOINT_FILE.exists():
            try:
                data = json.loads(CHECKPOINT_FILE.read_text(encoding="utf-8"))
                self.max_event_ts = float(data.get("max_event_ts", 0.0))
                self.processed_tx_ids = set(data.get("processed_tx_ids", []))
                self.user_windows = data.get("user_windows", {})
                self.reference_amounts = data.get("reference_amounts", [])
                print(f"[CHECKPOINT] Restored state: {len(self.processed_tx_ids)} unique tx_ids, watermark={self.max_event_ts:.1f}")
            except Exception as e:
                print(f"[CHECKPOINT] Failed to restore: {e}")

    def save_checkpoint(self):
        t0 = time.perf_counter()
        now_s = time.time()
        expired_users = [
            uid for uid, st in self.user_windows.items()
            if (now_s - st.get("updated_at", now_s)) > STATE_TTL_SEC
        ]
        for uid in expired_users:
            del self.user_windows[uid]

        STATE_SIZE_KEYS.set(len(self.user_windows))
        tmp_file = CHECKPOINT_FILE.with_suffix(".tmp")
        payload = {
            "max_event_ts": self.max_event_ts,
            "processed_tx_ids": list(self.processed_tx_ids)[-50000:],
            "user_windows": self.user_windows,
            "reference_amounts": self.reference_amounts[-1000:],
        }
        tmp_file.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp_file, CHECKPOINT_FILE)
        dur = time.perf_counter() - t0
        CHECKPOINT_DURATION_SEC.set(dur)
        self.last_checkpoint_ts = now_s

    def validate_event(self, tx: dict):
        required = ("tx_id", "user_id", "amount", "event_time")
        for k in required:
            if k not in tx or tx[k] is None:
                raise ValueError(f"Missing required field: {k}")
        amt = float(tx["amount"])
        if amt <= 0 or amt > 1_000_000:
            raise ValueError(f"Out of range amount: {amt}")
        if int(tx["user_id"]) <= 0:
            raise ValueError(f"Invalid user_id: {tx['user_id']}")

    def update_feature_store_and_get_features(self, user_id: int, amount: float, event_ts: float) -> dict:
        uid_str = str(user_id)
        st = self.user_windows.get(uid_str, {"tx_times": [], "amounts": [], "updated_at": time.time()})
        cutoff = event_ts - 60.0
        paired = [(t, a) for t, a in zip(st["tx_times"], st["amounts"]) if t >= cutoff]
        paired.append((event_ts, amount))

        st["tx_times"] = [p[0] for p in paired][-50:]
        st["amounts"] = [p[1] for p in paired][-50:]
        st["updated_at"] = time.time()
        self.user_windows[uid_str] = st

        velocity_1m = float(len(st["amounts"]))
        avg_amount = float(np.mean(st["amounts"]))
        amount_ratio = float(amount / max(avg_amount, 1.0))
        hour = datetime.fromtimestamp(event_ts, tz=timezone.utc).hour
        is_night = 1.0 if (hour >= 23 or hour <= 5) else 0.0

        pipe = self.r.pipeline()
        pipe.hset(f"user_features:{uid_str}", mapping={
            "velocity_1m": velocity_1m,
            "avg_amount": round(avg_amount, 3),
            "last_amount": round(amount, 3),
            "event_ts": event_ts,
        })
        pipe.expire(f"user_features:{uid_str}", STATE_TTL_SEC)
        pipe.execute()

        return {
            "velocity_1m": velocity_1m,
            "avg_amount": avg_amount,
            "amount_ratio": amount_ratio,
            "is_night": is_night,
        }

    def score_with_retry(self, payload: dict, max_retries: int = 3) -> dict:
        delay = 0.01
        for attempt in range(max_retries):
            try:
                resp = self.http.post(f"{MODEL_URL}/predict", json=payload, timeout=1.5)
                resp.raise_for_status()
                return resp.json()
            except Exception as e:
                if attempt == max_retries - 1:
                    raise e
                time.sleep(delay)
                delay *= 2

    def run(self):
        start_http_server(8001)
        print("[STREAM] Prometheus metrics exposed on :8001")

        consumer = None
        while consumer is None:
            try:
                consumer = KafkaConsumer(
                    "transactions",
                    bootstrap_servers=KAFKA_BOOTSTRAP,
                    group_id="flink-fraud-detector-group",
                    auto_offset_reset="earliest",
                    enable_auto_commit=False,
                    value_deserializer=lambda m: m.decode("utf-8"),
                )
            except Exception as e:
                print(f"[STREAM] Waiting for Kafka ({e})...")
                time.sleep(2)

        msg_since_commit = 0
        producer = KafkaProducer(
            bootstrap_servers=KAFKA_BOOTSTRAP,
            acks="all",
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        )
        print("[STREAM] Connected to Kafka KRaft broker. Processing real-time stream...")

        for msg in consumer:
            t_start = time.perf_counter()
            try:
                tx = json.loads(msg.value)
                self.validate_event(tx)
            except Exception as val_err:
                DLQ_EVENTS_TOTAL.inc()
                producer.send("dlq-transactions", {
                    "raw": msg.value,
                    "error": str(val_err),
                    "dlq_ts": datetime.now(timezone.utc).isoformat(),
                })
                consumer.commit()
                continue

            tx_id = str(tx["tx_id"])
            if tx_id in self.processed_tx_ids:
                consumer.commit()
                continue

            event_ts = float(tx["event_time"])
            if event_ts > self.max_event_ts:
                self.max_event_ts = event_ts

            watermark = self.max_event_ts - WATERMARK_DELAY_SEC
            is_late = event_ts < (watermark - ALLOWED_LATENESS_SEC)

            if is_late:
                LATE_EVENTS_TOTAL.inc()
                tx["late_lag_sec"] = round(watermark - event_ts, 2)
                tx["processed_ts"] = time.time()
                producer.send("late-transactions", tx)
                self.r.incr("stats:late_events_count")
                self.processed_tx_ids.add(tx_id)
                consumer.commit()
                continue

            user_id = int(tx["user_id"])
            amount = float(tx["amount"])
            feats = self.update_feature_store_and_get_features(user_id, amount, event_ts)

            score_req = {
                "tx_id": tx_id,
                "user_id": user_id,
                "amount": amount,
                **feats,
            }
            pred = self.score_with_retry(score_req)

            e2e_ms = (time.perf_counter() - t_start) * 1000.0

            E2E_LATENCY_MS.observe(e2e_ms)
            EVENTS_PROCESSED.inc()
            out_record = {
                **pred,
                "amount": amount,
                "velocity_1m": feats["velocity_1m"],
		"avg_amount": round(feats["avg_amount"], 2),
                "e2e_latency_ms": round(e2e_ms, 3),
                "pred_ts": time.time(),
            }
            producer.send("predictions", out_record)
            self.r.rpush("recent_predictions", json.dumps(out_record))
            self.r.ltrim("recent_predictions", -2000, -1)

            if pred["is_fraud"]:
                FRAUD_ALERTS_TOTAL.inc()
                producer.send("fraud-alerts", out_record)
                self.r.incr("stats:fraud_alerts_count")

            if len(self.reference_amounts) < 500:
                self.reference_amounts.append(amount)
            else:
                self.current_amounts.append(amount)
                if len(self.current_amounts) >= 200:
                    psi_val = compute_psi(np.array(self.reference_amounts), np.array(self.current_amounts[-300:]))
                    DATA_DRIFT_PSI.set(psi_val)
                    self.r.set("stats:data_drift_psi", f"{psi_val:.4f}")
                    if len(self.current_amounts) > 600:
                        self.current_amounts = self.current_amounts[-300:]

            self.processed_tx_ids.add(tx_id)
            msg_since_commit += 1
            if msg_since_commit >= 50:
                consumer.commit()
                msg_since_commit = 0

            if (time.time() - self.last_checkpoint_ts) >= 1.0:
                self.save_checkpoint()

if __name__ == "__main__":
    StreamProcessor().run()
