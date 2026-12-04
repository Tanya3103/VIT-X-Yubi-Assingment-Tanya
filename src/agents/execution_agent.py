"""Execution & Atomic Ledger Agent."""

from __future__ import annotations

from typing import Dict, List
from src.core.enums import DecisionStatus, MarketRegime, OrderSide
from src.core.exceptions import LedgerInvariantError
from src.core.models import (
    Asset,
    ClientAccount,
    ComplianceDecision,
    Fill,
    MarketState,
)


class ExecutionAgent:
    """Executes compliant orders with realistic costs and atomic ledger guarantees."""

    def __init__(self, universe: Dict[str, Asset]) -> None:
        self.universe = universe

    @staticmethod
    def _slippage_rate(regime: MarketRegime) -> float:
        return 0.0008 if regime in (MarketRegime.HIGH_VOL, MarketRegime.BEAR_DRAWDOWN) else 0.0002

    def accrue_cash_yield(self, account: ClientAccount) -> None:
        """Accrue 1 trading day of risk-free interest on cash balance."""
        cash_asset = self.universe.get("CASH_USD")
        annual_yield = cash_asset.annual_yield if cash_asset else 0.04
        account.cash *= 1.0 + annual_yield / 252.0

    def execute(
        self,
        account: ClientAccount,
        decisions: List[ComplianceDecision],
        market_state: MarketState,
    ) -> List[Fill]:
        """Execute approved/clipped orders (sells first, then buys) atomically."""
        executable = [
            d
            for d in decisions
            if d.status in (DecisionStatus.APPROVED, DecisionStatus.CLIPPED) and d.approved_quantity > 1e-9
        ]
        if not executable:
            return []

        sells = [d for d in executable if d.order.side == OrderSide.SELL]
        buys = [d for d in executable if d.order.side == OrderSide.BUY]
        slip_rate = self._slippage_rate(market_state.regime)
        fills: List[Fill] = []

        for d in sells + buys:
            o = d.order
            qty = d.approved_quantity
            mid_price = market_state.prices[o.ticker]

            if o.side == OrderSide.SELL:
                held = account.holdings.get(o.ticker, 0.0)
                qty = min(qty, held)
                if qty <= 1e-10:
                    continue
                exec_price = mid_price * (1.0 - slip_rate)
                gross = qty * exec_price
                commission = max(1.0, gross * 0.0005)
                slippage_cost = qty * mid_price * slip_rate
                net_cash_delta = gross - commission

                account.holdings[o.ticker] = max(0.0, held - qty)
                if account.holdings[o.ticker] <= 1e-10:
                    account.holdings.pop(o.ticker, None)
                account.cash += net_cash_delta
            else:
                exec_price = mid_price * (1.0 + slip_rate)
                gross = qty * exec_price
                commission = max(1.0, gross * 0.0005)
                slippage_cost = qty * mid_price * slip_rate
                total_cost = gross + commission

                # Final atomic cash guard
                if total_cost > account.cash:
                    avail = max(0.0, account.cash - 1.0)
                    qty = avail / (exec_price * 1.0005)
                    if qty <= 1e-10:
                        continue
                    gross = qty * exec_price
                    commission = max(1.0, gross * 0.0005)
                    slippage_cost = qty * mid_price * slip_rate
                    total_cost = gross + commission

                net_cash_delta = -total_cost
                account.holdings[o.ticker] = account.holdings.get(o.ticker, 0.0) + qty
                account.cash -= total_cost

            fills.append(
                Fill(
                    account_id=account.account_id,
                    day=market_state.day,
                    ticker=o.ticker,
                    side=o.side,
                    quantity=qty,
                    exec_price=exec_price,
                    commission=commission,
                    slippage_cost=slippage_cost,
                    net_cash_delta=net_cash_delta,
                )
            )

        self.verify_ledger(account, market_state.prices)
        return fills

    @staticmethod
    def verify_ledger(account: ClientAccount, prices: Dict[str, float]) -> None:
        """Assert conservation of value, non-negative cash, and non-negative holdings."""
        if account.cash < -1e-6:
            raise LedgerInvariantError(f"Account {account.account_id} negative cash: {account.cash}")
        holdings_val = 0.0
        for t, qty in account.holdings.items():
            if qty < -1e-8:
                raise LedgerInvariantError(f"Account {account.account_id} negative qty for {t}: {qty}")
            holdings_val += qty * prices[t]
        nav = account.nav(prices)
        if abs(nav - (account.cash + holdings_val)) > 1e-6:
            raise LedgerInvariantError(f"Account {account.account_id} ledger mismatch: nav={nav}")
