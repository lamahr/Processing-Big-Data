import json
from datetime import datetime, timezone
from typing import Dict, List
import numpy as np
import pandas as pd
from scipy.stats import ks_2samp

def calculate_psi(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index (PSI) для оценки сдвига распределения признака."""
    ref = np.asarray(reference, dtype=float)
    cur = np.asarray(current, dtype=float)
    ref = ref[~np.isnan(ref)]
    cur = cur[~np.isnan(cur)]
    if len(ref) == 0 or len(cur) == 0:
        return 0.0

    quantiles = np.linspace(0, 100, bins + 1)
    bin_edges = np.unique(np.percentile(ref, quantiles))
    if len(bin_edges) < 3:
        bin_edges = np.linspace(min(ref.min(), cur.min()), max(ref.max(), cur.max()) + 1e-6, bins + 1)

    ref_counts, _ = np.histogram(ref, bins=bin_edges)
    cur_counts, _ = np.histogram(cur, bins=bin_edges)

    ref_pct = np.clip(ref_counts / max(len(ref), 1), 1e-6, 1.0)
    cur_pct = np.clip(cur_counts / max(len(cur), 1), 1e-6, 1.0)
    return float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))

def monitor_dataframe_drift(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    feature_cols: List[str],
    psi_threshold: float = 0.2,
    missing_threshold: float = 0.05,
) -> Dict:
    """Комплексная проверка Data Quality (пропуски, диапазоны) и Data Drift (PSI + KS-test)."""
    feature_reports = []
    alerts = []

    for col in feature_cols:
        missing_rate = float(current_df[col].isna().mean())
        psi_val = calculate_psi(reference_df[col].values, current_df[col].values)
        ks_stat, ks_pval = ks_2samp(reference_df[col].dropna().values, current_df[col].dropna().values)

        ref_min, ref_max = float(reference_df[col].min()), float(reference_df[col].max())
        cur_min, cur_max = float(current_df[col].min()), float(current_df[col].max())
        out_of_range = bool((cur_min < ref_min * 0.5) or (cur_max > ref_max * 2.5))

        is_drifted = bool(psi_val > psi_threshold)
        if missing_rate > missing_threshold:
            alerts.append(f"HIGH_MISSING_RATE: {col} ({missing_rate:.2%} > {missing_threshold:.0%})")
        if is_drifted:
            alerts.append(f"DATA_DRIFT_PSI: {col} (PSI={psi_val:.4f} > {psi_threshold})")

        feature_reports.append({
            "feature": col,
            "missing_pct": round(missing_rate * 100, 2),
            "psi": round(psi_val, 4),
            "ks_stat": round(float(ks_stat), 4),
            "ks_pvalue": round(float(ks_pval), 4),
            "out_of_range": out_of_range,
            "status": "ALERT" if is_drifted else "OK",
        })

    mean_psi = float(np.mean([r["psi"] for r in feature_reports]))
    max_psi = float(np.max([r["psi"] for r in feature_reports]))
    return {
        "timestamp": datetime.now(timezone.utc).isoformat() + "Z",
        "mean_psi": round(mean_psi, 4),
        "max_psi": round(max_psi, 4),
        "drift_detected": len(alerts) > 0,
        "alerts": alerts,
        "features": feature_reports,
    }
