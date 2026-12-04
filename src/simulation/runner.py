"""End-to-end 2-year simulation runner and artifact exporter."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional
import numpy as np

from src.agents.orchestrator import PortfolioOrchestrator
from src.core.models import SimulationReport
from src.metrics.performance import compute_60_40_benchmark, summarize_accounts
from src.metrics.telemetry import compute_latency_stats
from src.simulation.client_gen import generate_client_accounts
from src.simulation.market_gen import generate_market_prices, load_market_prices_csv
from src.simulation.universe import build_default_universe


def run_simulation(
    num_accounts: int = 50,
    num_days: int = 504,
    seed: int = 42,
    adversarial: bool = False,
    market_csv: Optional[str] = None,
    strict_compliance: bool = True,
    output_dir: Optional[str] = "artifacts",
) -> SimulationReport:
    """Execute the full multi-agent portfolio simulation and return a SimulationReport."""
    universe = build_default_universe()
    if market_csv:
        price_history = load_market_prices_csv(market_csv)
        num_days = len(price_history)
    else:
        price_history = generate_market_prices(
            universe=universe,
            num_days=num_days,
            seed=seed,
            adversarial=adversarial,
        )

    accounts = generate_client_accounts(
        universe=universe,
        num_accounts=num_accounts,
        seed=seed,
        num_days=num_days,
    )

    orchestrator = PortfolioOrchestrator(
        universe=universe,
        accounts=accounts,
        strict_compliance=strict_compliance,
    )

    t_start = time.perf_counter()
    snapshots, _ = orchestrator.run_horizon(price_history)
    total_runtime = time.perf_counter() - t_start

    per_account = summarize_accounts(accounts, snapshots)
    bench = compute_60_40_benchmark(price_history)
    latency = compute_latency_stats(
        orchestrator.decision_latencies_ms,
        total_runtime_seconds=total_runtime,
        total_account_days=num_accounts * num_days,
    )

    report = SimulationReport(
        num_accounts=num_accounts,
        num_days=num_days,
        seed=seed,
        adversarial_mode=adversarial,
        total_proposed_orders=sum(s.proposed_orders for s in snapshots),
        total_approved_orders=sum(s.approved_orders for s in snapshots),
        total_clipped_orders=sum(s.clipped_orders for s in snapshots),
        total_rejected_orders=sum(s.rejected_orders for s in snapshots),
        total_compliance_breaches=sum(s.breach_count for s in snapshots),
        total_runtime_seconds=round(total_runtime, 4),
        throughput_account_days_per_sec=latency["throughput_account_days_per_sec"],
        p50_decision_ms=latency["p50_decision_ms"],
        p95_decision_ms=latency["p95_decision_ms"],
        p99_decision_ms=latency["p99_decision_ms"],
        mean_annualized_return=round(float(np.mean([a["annualized_return"] for a in per_account])), 4),
        mean_sharpe_ratio=round(float(np.mean([a["sharpe_ratio"] for a in per_account])), 3),
        mean_sortino_ratio=round(float(np.mean([a["sortino_ratio"] for a in per_account])), 3),
        worst_max_drawdown=round(float(np.min([a["max_drawdown"] for a in per_account])), 4),
        benchmark_annualized_return=round(bench["annualized_return"], 4),
        benchmark_sharpe_ratio=round(bench["sharpe_ratio"], 3),
        per_account_summary=per_account,
    )

    if output_dir:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        (out_path / "report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")

    return report
