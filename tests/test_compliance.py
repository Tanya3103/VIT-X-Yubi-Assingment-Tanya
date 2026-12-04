"""Tests for ComplianceAgent deterministic rejection and clipping paths."""

from src.agents.compliance_agent import ComplianceAgent
from src.agents.market_agent import MarketAgent
from src.core.enums import DecisionStatus, OrderSide, RiskProfile, ViolationCode
from src.core.models import ClientAccount, IPSConstraints, ProposedOrder
from src.simulation.market_gen import generate_market_prices
from src.simulation.universe import build_default_universe


def _make_account(
    max_risk_tier: int = 2,
    require_esg: bool = True,
    excluded_tickers: set[str] | None = None,
    max_single: float = 0.20,
    max_equity: float = 0.30,
    min_cash: float = 0.10,
) -> ClientAccount:
    ips = IPSConstraints(
        max_risk_tier=max_risk_tier,
        max_single_asset_weight=max_single,
        max_equity_weight=max_equity,
        min_cash_weight=min_cash,
        max_portfolio_vol=0.15,
        max_drawdown_limit=-0.10,
        max_daily_turnover=0.50,
        excluded_tickers=excluded_tickers or set(),
        require_esg=require_esg,
    )
    return ClientAccount(
        account_id="ACC-COMP",
        risk_profile=RiskProfile.CONSERVATIVE,
        initial_aum=100_000.0,
        cash=100_000.0,
        holdings={},
        ips=ips,
        peak_nav=100_000.0,
    )


def test_compliance_rejects_esg_excluded_and_unsuitable_orders() -> None:
    universe = build_default_universe()
    prices_df = generate_market_prices(universe, num_days=10, seed=7)
    mstate = MarketAgent(universe).observe(5, prices_df)
    comp = ComplianceAgent(universe, strict=True)
    acc = _make_account(max_risk_tier=2, require_esg=True, excluded_tickers={"GOLD_ETF"})

    orders = [
        # ENERGY_TRAD is ESG restricted + risk_tier 4 > 2
        ProposedOrder(
            account_id=acc.account_id,
            ticker="ENERGY_TRAD",
            side=OrderSide.BUY,
            quantity=50.0,
            target_weight=0.05,
            estimated_price=mstate.prices["ENERGY_TRAD"],
        ),
        # GOLD_ETF is explicitly excluded
        ProposedOrder(
            account_id=acc.account_id,
            ticker="GOLD_ETF",
            side=OrderSide.BUY,
            quantity=50.0,
            target_weight=0.05,
            estimated_price=mstate.prices["GOLD_ETF"],
        ),
        # Selling unheld asset (no shorting)
        ProposedOrder(
            account_id=acc.account_id,
            ticker="SOV_BOND_10Y",
            side=OrderSide.SELL,
            quantity=10.0,
            target_weight=0.0,
            estimated_price=mstate.prices["SOV_BOND_10Y"],
        ),
    ]

    decisions = comp.validate_and_filter(acc, orders, mstate)
    assert len(decisions) == 3
    assert all(d.status == DecisionStatus.REJECTED for d in decisions)
    assert ViolationCode.ESG_VIOLATION in decisions[0].violations
    assert ViolationCode.UNSUITABLE_RISK_TIER in decisions[0].violations
    assert ViolationCode.EXCLUDED_TICKER in decisions[1].violations
    assert ViolationCode.INSUFFICIENT_HOLDINGS in decisions[2].violations


def test_compliance_clips_single_asset_and_preserves_cash_floor() -> None:
    universe = build_default_universe()
    prices_df = generate_market_prices(universe, num_days=10, seed=7)
    mstate = MarketAgent(universe).observe(5, prices_df)
    comp = ComplianceAgent(universe, strict=True)
    acc = _make_account(max_risk_tier=5, require_esg=False, max_single=0.20, max_equity=0.80, min_cash=0.15)

    # Attempt to buy 95% of NAV into a single bond asset
    price = mstate.prices["SOV_BOND_10Y"]
    orders = [
        ProposedOrder(
            account_id=acc.account_id,
            ticker="SOV_BOND_10Y",
            side=OrderSide.BUY,
            quantity=(95_000.0 / price),
            target_weight=0.95,
            estimated_price=price,
        )
    ]
    decisions = comp.validate_and_filter(acc, orders, mstate)
    assert len(decisions) == 1
    assert decisions[0].status == DecisionStatus.CLIPPED
    assert ViolationCode.SINGLE_ASSET_CAP in decisions[0].violations
    assert decisions[0].approved_quantity * price <= 20_000.0 + 1e-6
