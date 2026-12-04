"""Core Pydantic domain models for accounts, IPS constraints, orders, and state."""

from __future__ import annotations

from typing import Dict, List, Optional, Set
from pydantic import BaseModel, Field, model_validator

from src.core.enums import (
    AssetClass,
    DecisionStatus,
    MarketRegime,
    OrderSide,
    RiskProfile,
    ViolationCode,
)


class Asset(BaseModel):
    """Investable instrument metadata."""

    ticker: str
    name: str
    asset_class: AssetClass
    sector: str
    risk_tier: int = Field(ge=1, le=5)
    esg_restricted_flag: bool = False
    annual_yield: float = Field(default=0.0, ge=0.0, le=0.25)
    base_vol: float = Field(default=0.15, ge=0.0, le=1.0)
    base_return: float = Field(default=0.07, ge=-0.5, le=0.5)


class MarketState(BaseModel):
    """Point-in-time market snapshot (strictly t <= current_day)."""

    day: int = Field(ge=0)
    tickers: List[str]
    prices: Dict[str, float]
    expected_returns: Dict[str, float]
    cov_matrix: List[List[float]]
    regime: MarketRegime
    market_vol: float = Field(ge=0.0)
    market_drawdown: float = Field(le=0.0)


class IPSConstraints(BaseModel):
    """Client Investment Policy Statement (IPS) hard constraints."""

    max_risk_tier: int = Field(ge=1, le=5)
    max_single_asset_weight: float = Field(gt=0.0, le=1.0)
    max_equity_weight: float = Field(ge=0.0, le=1.0)
    min_cash_weight: float = Field(ge=0.0, le=1.0)
    max_portfolio_vol: float = Field(gt=0.0, le=1.0)
    max_drawdown_limit: float = Field(lt=0.0, ge=-0.95)
    max_daily_turnover: float = Field(gt=0.0, le=2.0)
    excluded_tickers: Set[str] = Field(default_factory=set)
    excluded_sectors: Set[str] = Field(default_factory=set)
    require_esg: bool = False
    rebalance_threshold: float = Field(default=0.04, gt=0.0, le=0.5)

    @model_validator(mode="after")
    def validate_cash_vs_single_asset(self) -> "IPSConstraints":
        if self.min_cash_weight > 0.95:
            raise ValueError("min_cash_weight cannot exceed 0.95")
        return self


class CashFlowEvent(BaseModel):
    """Scheduled or ad-hoc client deposit (+) or withdrawal (-)."""

    day: int = Field(ge=0)
    amount: float
    description: str = "Scheduled cashflow"


class ClientAccount(BaseModel):
    """Mutable state of a single client portfolio."""

    account_id: str
    risk_profile: RiskProfile
    initial_aum: float = Field(gt=0.0)
    cash: float = Field(ge=0.0)
    holdings: Dict[str, float] = Field(default_factory=dict)
    ips: IPSConstraints
    target_weights: Dict[str, float] = Field(default_factory=dict)
    peak_nav: float = Field(gt=0.0)
    cashflows: List[CashFlowEvent] = Field(default_factory=list)

    def nav(self, prices: Dict[str, float]) -> float:
        """Compute current Net Asset Value (cash + mark-to-market holdings)."""
        holdings_val = sum(
            qty * prices[ticker]
            for ticker, qty in self.holdings.items()
            if qty > 0.0
        )
        return self.cash + holdings_val

    def weights(self, prices: Dict[str, float]) -> Dict[str, float]:
        """Compute current portfolio weights including cash."""
        total = self.nav(prices)
        if total <= 0.0:
            return {"CASH_USD": 1.0}
        w: Dict[str, float] = {}
        for ticker, qty in self.holdings.items():
            if qty > 0.0:
                w[ticker] = (qty * prices[ticker]) / total
        w["CASH_USD"] = self.cash / total
        return w


class ProposedOrder(BaseModel):
    """Order proposed by AllocationAgent prior to compliance review."""

    account_id: str
    ticker: str
    side: OrderSide
    quantity: float = Field(gt=0.0)
    target_weight: float = Field(ge=0.0, le=1.0)
    estimated_price: float = Field(gt=0.0)


class ComplianceDecision(BaseModel):
    """Deterministic pre-trade/post-trade decision from ComplianceAgent."""

    order: ProposedOrder
    status: DecisionStatus
    approved_quantity: float = Field(ge=0.0)
    violations: List[ViolationCode] = Field(default_factory=list)
    reason: str = "Compliant"


class Fill(BaseModel):
    """Executed order fill recorded by ExecutionAgent."""

    account_id: str
    day: int
    ticker: str
    side: OrderSide
    quantity: float = Field(gt=0.0)
    exec_price: float = Field(gt=0.0)
    commission: float = Field(ge=0.0)
    slippage_cost: float = Field(ge=0.0)
    net_cash_delta: float


class DailySnapshot(BaseModel):
    """Daily mark-to-market snapshot for an account."""

    day: int
    account_id: str
    nav: float
    cash: float
    cash_weight: float
    equity_weight: float
    drawdown: float
    regime: MarketRegime
    proposed_orders: int = 0
    approved_orders: int = 0
    clipped_orders: int = 0
    rejected_orders: int = 0
    breach_count: int = 0
    turnover: float = 0.0


class SimulationReport(BaseModel):
    """Aggregate end-of-simulation report."""

    num_accounts: int
    num_days: int
    seed: int
    adversarial_mode: bool
    total_proposed_orders: int
    total_approved_orders: int
    total_clipped_orders: int
    total_rejected_orders: int
    total_compliance_breaches: int
    total_runtime_seconds: float
    throughput_account_days_per_sec: float
    p50_decision_ms: float
    p95_decision_ms: float
    p99_decision_ms: float
    mean_annualized_return: float
    mean_sharpe_ratio: float
    mean_sortino_ratio: float
    worst_max_drawdown: float
    benchmark_annualized_return: float
    benchmark_sharpe_ratio: float
    per_account_summary: List[Dict[str, object]]
