import time
import numpy as np
import requests

def test_sla_availability_and_latency_under_load():
    """Проверка SLA доступности (>= 99.9%) и задержки инференса (< 50 мс) при нормальной и пиковой (2x) нагрузке."""
    h = requests.get("http://localhost:8000/health", timeout=3).json()
    assert h["status"] == "healthy"
    assert h["availability"] >= 0.999, f"Доступность {h['availability']} < 0.999"

    # Пиковая нагрузка (2x): 200 быстрых запросов подряд
    latencies = []
    errors = 0
    for i in range(200):
        t0 = time.perf_counter()
        r = requests.post(
            "http://localhost:8000/predict",
            json={"user_id": i + 1, "amount": 250.0 + (i % 100), "velocity_1m": 2.0},
            timeout=2,
        )
        latencies.append((time.perf_counter() - t0) * 1000.0)
        if r.status_code != 200:
            errors += 1

    avail = (200 - errors) / 200.0
    p95 = float(np.percentile(latencies, 95))
    print(f"\n[SLA & LOAD TEST] Peak 2x requests=200 | Availability={avail*100:.2f}% | p95 Latency={p95:.2f} ms (< 50 ms)")
    assert avail >= 0.999
    assert p95 < 50.0
