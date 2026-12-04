"""Runtime latency and throughput telemetry helpers."""

from __future__ import annotations

from typing import Dict, List
import numpy as np


def compute_latency_stats(
    latencies_ms: List[float],
    total_runtime_seconds: float,
    total_account_days: int,
) -> Dict[str, float]:
    """Compute p50/p95/p99 per-account-day latency and throughput."""
    if not latencies_ms:
        return {
            "p50_decision_ms": 0.0,
            "p95_decision_ms": 0.0,
            "p99_decision_ms": 0.0,
            "throughput_account_days_per_sec": 0.0,
        }
    arr = np.array(latencies_ms, dtype=float)
    throughput = total_account_days / max(total_runtime_seconds, 1e-6)
    return {
        "p50_decision_ms": round(float(np.percentile(arr, 50)), 4),
        "p95_decision_ms": round(float(np.percentile(arr, 95)), 4),
        "p99_decision_ms": round(float(np.percentile(arr, 99)), 4),
        "throughput_account_days_per_sec": round(float(throughput), 2),
    }
