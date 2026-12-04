"""Deterministic generator for 50 heterogeneous client accounts & IPS profiles."""

from __future__ import annotations

from typing import Dict, List, Set
import numpy as np

from src.core.enums import RiskProfile
from src.core.models import Asset, CashFlowEvent, ClientAccount, IPSConstraints


_PROFILE_TEMPLATES: Dict[RiskProfile, Dict[str, float | int]] = {
    RiskProfile.CONSERVATIVE: {
        "max_risk_tier": 2,
        "max_single_asset_weight": 0.25,
        "max_equity_weight": 0.20,
        "min_cash_weight": 0.10,
        "max_portfolio_vol": 0.07,
        "max_drawdown_limit": -0.06,
        "max_daily_turnover": 0.20,
        "rebalance_threshold": 0.03,
    },
    RiskProfile.MODERATELY_CONSERVATIVE: {
        "max_risk_tier": 3,
        "max_single_asset_weight": 0.22,
        "max_equity_weight": 0.40,
        "min_cash_weight": 0.07,
        "max_portfolio_vol": 0.10,
        "max_drawdown_limit": -0.10,
        "max_daily_turnover": 0.25,
        "rebalance_threshold": 0.035,
    },
    RiskProfile.BALANCED: {
        "max_risk_tier": 4,
        "max_single_asset_weight": 0.20,
        "max_equity_weight": 0.60,
        "min_cash_weight": 0.05,
        "max_portfolio_vol": 0.13,
        "max_drawdown_limit": -0.15,
        "max_daily_turnover": 0.25,
        "rebalance_threshold": 0.04,
    },
    RiskProfile.GROWTH: {
        "max_risk_tier": 5,
        "max_single_asset_weight": 0.22,
        "max_equity_weight": 0.80,
        "min_cash_weight": 0.03,
        "max_portfolio_vol": 0.18,
        "max_drawdown_limit": -0.22,
        "max_daily_turnover": 0.30,
        "rebalance_threshold": 0.045,
    },
    RiskProfile.AGGRESSIVE: {
        "max_risk_tier": 5,
        "max_single_asset_weight": 0.25,
        "max_equity_weight": 0.92,
        "min_cash_weight": 0.02,
        "max_portfolio_vol": 0.24,
        "max_drawdown_limit": -0.30,
        "max_daily_turnover": 0.35,
        "rebalance_threshold": 0.05,
    },
}


def generate_client_accounts(
    universe: Dict[str, Asset],
    num_accounts: int = 50,
    seed: int = 42,
    num_days: int = 504,
) -> List[ClientAccount]:
    """Generate `num_accounts` distinct client accounts with heterogeneous IPS constraints."""
    rng = np.random.default_rng(seed + 1000)
    profiles = list(RiskProfile)
    non_cash_tickers = [t for t, a in universe.items() if t != "CASH_USD"]

    accounts: List[ClientAccount] = []
    for idx in range(num_accounts):
        profile = profiles[idx % len(profiles)]
        tmpl = _PROFILE_TEMPLATES[profile]

        # Log-uniform AUM between $100,000 and $25,000,000
        initial_aum = float(np.round(np.exp(rng.uniform(np.log(100_000), np.log(25_000_000))), 2))

        require_esg = bool(rng.random() < 0.35)
        excluded_tickers: Set[str] = set()
        if rng.random() < 0.25:
            # Exclude 1 random non-core ticker (never sovereign bonds or cash)
            candidates = [t for t in non_cash_tickers if universe[t].risk_tier >= 3]
            if candidates:
                excluded_tickers.add(str(rng.choice(candidates)))

        excluded_sectors: Set[str] = set()
        if rng.random() < 0.20:
            excluded_sectors.add("Emerging Markets")

        # Slight per-client customization around profile template
        min_cash = float(np.clip(float(tmpl["min_cash_weight"]) + rng.uniform(-0.01, 0.03), 0.02, 0.20))
        max_eq = float(np.clip(float(tmpl["max_equity_weight"]) + rng.uniform(-0.05, 0.05), 0.15, 0.95))
        max_single = float(np.clip(float(tmpl["max_single_asset_weight"]) + rng.uniform(-0.02, 0.03), 0.12, 0.30))

        ips = IPSConstraints(
            max_risk_tier=int(tmpl["max_risk_tier"]),
            max_single_asset_weight=round(max_single, 4),
            max_equity_weight=round(max_eq, 4),
            min_cash_weight=round(min_cash, 4),
            max_portfolio_vol=float(tmpl["max_portfolio_vol"]),
            max_drawdown_limit=float(tmpl["max_drawdown_limit"]),
            max_daily_turnover=float(tmpl["max_daily_turnover"]),
            excluded_tickers=excluded_tickers,
            excluded_sectors=excluded_sectors,
            require_esg=require_esg,
            rebalance_threshold=float(tmpl["rebalance_threshold"]),
        )

        # Scheduled quarterly deposits or withdrawals
        cashflows: List[CashFlowEvent] = []
        for q_day in range(63, num_days, 63):
            if rng.random() < 0.45:
                pct = float(rng.uniform(-0.08, 0.10))
                cashflows.append(
                    CashFlowEvent(
                        day=q_day,
                        amount=round(initial_aum * pct, 2),
                        description="Quarterly client deposit" if pct > 0 else "Quarterly client withdrawal",
                    )
                )

        accounts.append(
            ClientAccount(
                account_id=f"ACC-{idx + 1:03d}",
                risk_profile=profile,
                initial_aum=initial_aum,
                cash=initial_aum,
                holdings={},
                ips=ips,
                target_weights={},
                peak_nav=initial_aum,
                cashflows=cashflows,
            )
        )

    return accounts
