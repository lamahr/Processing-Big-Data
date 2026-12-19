import os
import time
import numpy as np
import requests

TARGET_URL = os.getenv("TARGET_URL", "http://model_server:8000/predict")
RPS = int(os.getenv("RPS", "25"))

def main():
    rng = np.random.default_rng(42)
    session = requests.Session()
    print(f"[LOAD GENERATOR] Sending ~{RPS} tx/sec to {TARGET_URL}...")
    while True:
        try:
            payload = {
                "user_id": int(rng.integers(1, 10000)),
                "amount": float(np.round(rng.lognormal(4.5, 0.9), 2)),
                "velocity_1m": float(rng.integers(1, 6)),
            }
            session.post(TARGET_URL, json=payload, timeout=1.0)
        except Exception:
            time.sleep(1.0)
        time.sleep(1.0 / max(RPS, 1))

if __name__ == "__main__":
    main()
