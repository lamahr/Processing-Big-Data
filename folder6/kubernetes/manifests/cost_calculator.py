def calculate_gpu_cost_model(gpu_hour_cost: float = 2.48, query_seconds: float = 45.0, init_seconds: float = 2.5) -> dict:
    """Расчёт окупаемости GPU-ускорения (cuDF / RAPIDS SQLPlugin) из Части 3.7."""
    utilization = query_seconds / (query_seconds + init_seconds)
    cost = gpu_hour_cost * (query_seconds + init_seconds) / 3600.0
    break_even = query_seconds >= 30.0
    return {
        "gpu_hour_cost_usd": gpu_hour_cost,
        "query_seconds": query_seconds,
        "init_seconds": init_seconds,
        "utilization_pct": round(utilization * 100.0, 1),
        "query_cost_usd": round(cost, 4),
        "break_even": break_even,
    }

if __name__ == "__main__":
    print("GPU Cost Model (45s heavy aggregation):", calculate_gpu_cost_model(2.48, 45.0, 2.5))
    print("GPU Cost Model (10s short query):", calculate_gpu_cost_model(2.48, 10.0, 2.5))
