"""Quantitative portfolio performance and benchmark analytics."""

from __future__ import annotations

from typing import Dict, List
import numpy as np
import pandas as pd

from src.core.models import ClientAccount, DailySnapshot


def compute_return_metrics(nav_series: np.ndarray, risk_free_rate: float = 0.04) -> Dict[str, float]:
    """Compute annualized return, volatility, Sharpe, Sortino, and max drawdown."""
    if len(nav_series) < 2:
        return {
            "annualized_return": 0.0,
            "annualized_vol": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "max_drawdown": 0.0,
        }

    rets = np.diff(nav_series) / np.maximum(nav_series[:-1], 1e-9)
    n_days = len(rets)
    total_factor = nav_series[-1] / max(nav_series[0], 1e-9)
    ann_return = float(total_factor ** (252.0 / n_days) - 1.0) if total_factor > 0 else -1.0
    ann_vol = float(np.std(rets, ddof=1) * np.sqrt(252.0))

    rf_daily = risk_free_rate / 252.0
    excess = rets - rf_daily
    sharpe = float((np.mean(excess) * 252.0) / ann_vol) if ann_vol > 1e-9 else 0.0

    downside = np.minimum(0.0, excess)
    downside_dev = float(np.sqrt(np.mean(downside ** 2)) * np.sqrt(252.0))
    sortino = float((np.mean(excess) * 252.0) / downside_dev) if downside_dev > 1e-9 else 0.0

    peaks = np.maximum.accumulate(nav_series)
    drawdowns = nav_series / np.maximum(peaks, 1e-9) - 1.0
    max_dd = float(np.min(drawdowns))

    return {
        "annualized_return": ann_return,
        "annualized_vol": ann_vol,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "max_drawdown": max_dd,
    }


def compute_60_40_benchmark(price_history: pd.DataFrame) -> Dict[str, float]:
    """Compute a passive 60% US_LARGE / 40% SOV_BOND_10Y benchmark over the same horizon."""
    if "US_LARGE" not in price_history.columns or "SOV_BOND_10Y" not in price_history.columns:
        # Fallback to equal-weight across all columns
        norm = price_history / price_history.iloc[0]
        nav = norm.mean(axis=1).to_numpy(dtype=float)
        return compute_return_metrics(nav)

    eq_norm = price_history["US_LARGE"] / price_history["US_LARGE"].iloc[0]
    bond_norm = price_history["SOV_BOND_10Y"] / price_history["SOV_BOND_10Y"].iloc[0]
    nav = (0.60 * eq_norm + 0.40 * bond_norm).to_numpy(dtype=float)
    return compute_return_metrics(nav)


def summarize_accounts(
    accounts: List[ClientAccount],
    snapshots: List[DailySnapshot],
) -> List[Dict[str, object]]:
    """Build per-account performance and compliance summary."""
    by_acc: Dict[str, List[DailySnapshot]] = {a.account_id: [] for a in accounts}
    for s in snapshots:
        by_acc[s.account_id].append(s)

    summaries: List[Dict[str, object]] = []
    for acc in accounts:
        snaps = by_acc[acc.account_id]
        navs = np.array([s.nav for s in snaps], dtype=float)
        metrics = compute_return_metrics(navs)
        breaches = sum(s.breach_count for s in snaps)
        avg_turnover = float(np.mean([s.turnover for s in snaps])) if snaps else 0.0
        summaries.append(
            {
                "account_id": acc.account_id,
                "risk_profile": acc.risk_profile.value,
                "initial_aum": acc.initial_aum,
                "final_nav": round(float(navs[-1]), 2) if len(navs) else acc.initial_aum,
                "annualized_return": round(metrics["annualized_return"], 4),
                "annualized_vol": round(metrics["annualized_vol"], 4),
                "sharpe_ratio": round(metrics["sharpe_ratio"], 3),
                "sortino_ratio": round(metrics["sortino_ratio"], 3),
                "max_drawdown": round(metrics["max_drawdown"], 4),
                "avg_daily_turnover": round(avg_turnover, 5),
                "breaches": breaches,
            }
        )
    return summaries
