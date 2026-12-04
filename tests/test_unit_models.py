"""Unit tests for core domain models, IPS validation, and generators."""

import pytest
from pydantic import ValidationError

from src.core.enums import RiskProfile
from src.core.models import ClientAccount, IPSConstraints
from src.simulation.client_gen import generate_client_accounts
from src.simulation.market_gen import generate_market_prices
from src.simulation.universe import build_default_universe


def test_ips_invalid_cash_weight_rejected() -> None:
    with pytest.raises(ValidationError):
        IPSConstraints(
            max_risk_tier=3,
            max_single_asset_weight=0.25,
            max_equity_weight=0.50,
            min_cash_weight=0.98,
            max_portfolio_vol=0.12,
            max_drawdown_limit=-0.10,
            max_daily_turnover=0.25,
        )


def test_client_account_nav_and_weights() -> None:
    ips = IPSConstraints(
        max_risk_tier=3,
        max_single_asset_weight=0.25,
        max_equity_weight=0.50,
        min_cash_weight=0.05,
        max_portfolio_vol=0.12,
        max_drawdown_limit=-0.15,
        max_daily_turnover=0.25,
    )
    acc = ClientAccount(
        account_id="ACC-TEST",
        risk_profile=RiskProfile.BALANCED,
        initial_aum=100_000.0,
        cash=20_000.0,
        holdings={"US_LARGE": 400.0, "SOV_BOND_10Y": 400.0},
        ips=ips,
        peak_nav=100_000.0,
    )
    prices = {"US_LARGE": 100.0, "SOV_BOND_10Y": 100.0, "CASH_USD": 1.0}
    assert acc.nav(prices) == pytest.approx(100_000.0)
    w = acc.weights(prices)
    assert w["US_LARGE"] == pytest.approx(0.40)
    assert w["SOV_BOND_10Y"] == pytest.approx(0.40)
    assert w["CASH_USD"] == pytest.approx(0.20)


def test_generators_deterministic_and_heterogeneous() -> None:
    universe = build_default_universe()
    p1 = generate_market_prices(universe, num_days=60, seed=123)
    p2 = generate_market_prices(universe, num_days=60, seed=123)
    assert p1.equals(p2)
    assert (p1 > 0).all().all()

    accs = generate_client_accounts(universe, num_accounts=50, seed=123)
    assert len(accs) == 50
    assert len({a.account_id for a in accs}) == 50
    assert len({a.risk_profile for a in accs}) == 5
