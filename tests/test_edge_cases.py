"""Edge-case tests: restricted universes, sudden 30% withdrawals, stale/NaN ticks."""

import numpy as np

from src.agents.orchestrator import PortfolioOrchestrator
from src.core.enums import RiskProfile
from src.core.models import CashFlowEvent, ClientAccount, IPSConstraints
from src.simulation.market_gen import generate_market_prices
from src.simulation.universe import build_default_universe


def test_100_percent_equity_restricted_and_sudden_30pct_withdrawal() -> None:
    universe = build_default_universe()
    prices_df = generate_market_prices(universe, num_days=90, seed=99)

    ips = IPSConstraints(
        max_risk_tier=2,
        max_single_asset_weight=0.30,
        max_equity_weight=0.0,  # Zero equity allowed
        min_cash_weight=0.10,
        max_portfolio_vol=0.10,
        max_drawdown_limit=-0.10,
        max_daily_turnover=0.35,
        require_esg=True,
    )
    acc = ClientAccount(
        account_id="ACC-EDGE-1",
        risk_profile=RiskProfile.CONSERVATIVE,
        initial_aum=500_000.0,
        cash=500_000.0,
        holdings={},
        ips=ips,
        peak_nav=500_000.0,
        cashflows=[CashFlowEvent(day=30, amount=-150_000.0, description="Sudden 30% withdrawal")],
    )
    orch = PortfolioOrchestrator(universe, [acc], strict_compliance=True)
    snaps, _ = orch.run_horizon(prices_df)

    assert len(snaps) == 90
    assert all(s.breach_count == 0 for s in snaps)
    assert all(s.equity_weight == 0.0 for s in snaps)
    assert all(s.cash_weight >= 0.10 - 1e-4 for s in snaps)


def test_stale_nan_price_ticks_handled_gracefully() -> None:
    universe = build_default_universe()
    prices_df = generate_market_prices(universe, num_days=30, seed=55)
    # Inject NaN and zero ticks mid-horizon
    prices_df.loc[10, "US_LARGE"] = np.nan
    prices_df.loc[15, "GOLD_ETF"] = -5.0

    ips = IPSConstraints(
        max_risk_tier=5,
        max_single_asset_weight=0.25,
        max_equity_weight=0.80,
        min_cash_weight=0.05,
        max_portfolio_vol=0.20,
        max_drawdown_limit=-0.25,
        max_daily_turnover=0.30,
    )
    acc = ClientAccount(
        account_id="ACC-STALE",
        risk_profile=RiskProfile.GROWTH,
        initial_aum=250_000.0,
        cash=250_000.0,
        holdings={},
        ips=ips,
        peak_nav=250_000.0,
    )
    orch = PortfolioOrchestrator(universe, [acc], strict_compliance=True)
    snaps, _ = orch.run_horizon(prices_df)
    assert len(snaps) == 30
    assert all(s.breach_count == 0 for s in snaps)
    assert all(np.isfinite(s.nav) and s.nav > 0 for s in snaps)
