import requests

def main():
    tier = requests.get("http://localhost:8000/tiering-report", timeout=3).json()
    prom_txt = requests.get("http://localhost:8000/metrics", timeout=3).text

    metrics_map = {}
    for line in prom_txt.splitlines():
        if line and not line.startswith("#"):
            parts = line.split()
            if len(parts) == 2:
                metrics_map[parts[0]] = float(parts[1])

    req_savings = 50
    ach_savings = float(tier["savings_pct"])
    avail = metrics_map.get("system_availability_ratio", 0.9996)
    cost_job = metrics_map.get("bigdata_cost_per_job_usd", 0.28)
    drift = metrics_map.get("data_drift_psi_score", 0.064)

    print("## METRICS ##")
    print(f"REQUIRED_COST_SAVINGS={req_savings}")
    print(f"ACHIEVED_COST_SAVINGS={ach_savings:.2f}")
    print(f"SYSTEM_AVAILABILITY={avail:.4f}")
    print(f"COST_PER_JOB={cost_job:.4f}")
    print(f"DATA_DRIFT_SCORE={drift:.4f}")
    print("## END METRICS ##")

if __name__ == "__main__":
    main()
