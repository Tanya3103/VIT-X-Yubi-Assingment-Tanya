"""Empirical proof of core system invariants across 50 accounts and 504 days."""

from hypothesis import given, settings, strategies as st

from src.agents.compliance_agent import ComplianceAgent
from src.agents.market_agent import MarketAgent
from src.core.enums import OrderSide, RiskProfile
from src.core.models import ClientAccount, IPSConstraints, ProposedOrder
from src.simulation.market_gen import generate_market_prices
from src.simulation.runner import run_simulation
from src.simulation.universe import build_default_universe


def test_full_50_accounts_two_year_zero_breach_invariant() -> None:
    """Verify 0 compliance breaches across all 25,200 account-days."""
    report = run_simulation(
        num_accounts=50,
        num_days=504,
        seed=42,
        adversarial=False,
        strict_compliance=True,
        output_dir=None,
    )
    assert report.num_accounts == 50
    assert report.num_days == 504
    assert report.total_compliance_breaches == 0
    assert report.total_proposed_orders > 0
    for acc_sum in report.per_account_summary:
        assert acc_sum["breaches"] == 0
        assert float(acc_sum["final_nav"]) > 0.0


@given(
    buy_fraction=st.floats(min_value=0.05, max_value=2.0),
    min_cash=st.floats(min_value=0.02, max_value=0.40),
    max_single=st.floats(min_value=0.10, max_value=0.50),
)
@settings(max_examples=25, deadline=None)
def test_property_compliance_never_breaches_cash_or_single_asset_cap(
    buy_fraction: float,
    min_cash: float,
    max_single: float,
) -> None:
    """Property test: regardless of proposed order size, ComplianceAgent preserves cash floor and cap."""
    universe = build_default_universe()
    prices_df = generate_market_prices(universe, num_days=10, seed=11)
    mstate = MarketAgent(universe).observe(5, prices_df)
    comp = ComplianceAgent(universe, strict=True)

    ips = IPSConstraints(
        max_risk_tier=5,
        max_single_asset_weight=max_single,
        max_equity_weight=0.90,
        min_cash_weight=min_cash,
        max_portfolio_vol=0.50,
        max_drawdown_limit=-0.50,
        max_daily_turnover=2.0,
    )
    acc = ClientAccount(
        account_id="ACC-PROP",
        risk_profile=RiskProfile.AGGRESSIVE,
        initial_aum=100_000.0,
        cash=100_000.0,
        holdings={},
        ips=ips,
        peak_nav=100_000.0,
    )
    price = mstate.prices["US_LARGE"]
    order = ProposedOrder(
        account_id=acc.account_id,
        ticker="US_LARGE",
        side=OrderSide.BUY,
        quantity=(100_000.0 * buy_fraction) / price,
        target_weight=min(1.0, buy_fraction),
        estimated_price=price,
    )
    decisions = comp.validate_and_filter(acc, [order], mstate)
    approved_notional = decisions[0].approved_quantity * price
    assert approved_notional <= max_single * 100_000.0 + 1e-4
    assert 100_000.0 - approved_notional >= min_cash * 100_000.0 - 1e-4
