"""CLI entrypoint for the Autonomous Portfolio Management System."""

from __future__ import annotations

import argparse
from src.simulation.runner import run_simulation


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Yubi Challenge Problem 5: Autonomous Multi-Agent Portfolio Management System"
    )
    parser.add_argument("--accounts", type=int, default=50, help="Number of distinct client accounts")
    parser.add_argument("--days", type=int, default=504, help="Simulation horizon in trading days")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic random seed")
    parser.add_argument("--adversarial", action="store_true", help="Enable adversarial flash-crash & vol-spike mode")
    parser.add_argument("--market-csv", type=str, default=None, help="Optional out-of-sample market CSV path")
    parser.add_argument("--output-dir", type=str, default="artifacts", help="Directory for JSON report output")
    args = parser.parse_args()

    report = run_simulation(
        num_accounts=args.accounts,
        num_days=args.days,
        seed=args.seed,
        adversarial=args.adversarial,
        market_csv=args.market_csv,
        strict_compliance=True,
        output_dir=args.output_dir,
    )

    print("=" * 70)
    print("YUBI AUTONOMOUS PORTFOLIO MANAGEMENT SYSTEM — SIMULATION REPORT")
    print("=" * 70)
    print(f"Accounts Managed          : {report.num_accounts}")
    print(f"Horizon (Trading Days)    : {report.num_days} ({report.num_accounts * report.num_days:,} account-days)")
    print(f"Adversarial Stress Mode   : {report.adversarial_mode}")
    print(f"Total Compliance Breaches : {report.total_compliance_breaches}")
    print(f"Orders (Prop/Appr/Clip/Rej): {report.total_proposed_orders} / {report.total_approved_orders} / {report.total_clipped_orders} / {report.total_rejected_orders}")
    print("-" * 70)
    print(f"Mean Annualized Return    : {report.mean_annualized_return * 100:.2f}% (60/40 Bench: {report.benchmark_annualized_return * 100:.2f}%)")
    print(f"Mean Sharpe Ratio         : {report.mean_sharpe_ratio:.3f} (60/40 Bench: {report.benchmark_sharpe_ratio:.3f})")
    print(f"Mean Sortino Ratio        : {report.mean_sortino_ratio:.3f}")
    print(f"Worst Max Drawdown        : {report.worst_max_drawdown * 100:.2f}%")
    print("-" * 70)
    print(f"Total Runtime             : {report.total_runtime_seconds:.3f}s")
    print(f"Throughput                : {report.throughput_account_days_per_sec:,.1f} account-days/sec")
    print(f"Decision Latency (p50/p95/p99): {report.p50_decision_ms:.3f} / {report.p95_decision_ms:.3f} / {report.p99_decision_ms:.3f} ms")
    print("=" * 70)


if __name__ == "__main__":
    main()
