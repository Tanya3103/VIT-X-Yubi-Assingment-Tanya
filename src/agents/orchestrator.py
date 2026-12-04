"""Multi-Agent Portfolio Orchestrator."""

from __future__ import annotations

import time
from typing import Dict, List, Tuple
import pandas as pd

from src.agents.allocation_agent import AllocationAgent
from src.agents.compliance_agent import ComplianceAgent
from src.agents.execution_agent import ExecutionAgent
from src.agents.market_agent import MarketAgent
from src.core.enums import AssetClass, DecisionStatus, MarketRegime, OrderSide
from src.core.models import (
    Asset,
    ClientAccount,
    DailySnapshot,
    Fill,
    MarketState,
    ProposedOrder,
)


class PortfolioOrchestrator:
    """Coordinates Market, Allocation, Compliance, and Execution agents across accounts."""

    def __init__(
        self,
        universe: Dict[str, Asset],
        accounts: List[ClientAccount],
        strict_compliance: bool = True,
    ) -> None:
        self.universe = universe
        self.accounts = accounts
        self.market_agent = MarketAgent(universe)
        self.allocation_agent = AllocationAgent(universe)
        self.compliance_agent = ComplianceAgent(universe, strict=strict_compliance)
        self.execution_agent = ExecutionAgent(universe)

        self.prev_regime: MarketRegime | None = None
        self.snapshots: List[DailySnapshot] = []
        self.fills: List[Fill] = []
        self.decision_latencies_ms: List[float] = []

    def _handle_cashflows(
        self,
        account: ClientAccount,
        day: int,
        market_state: MarketState,
    ) -> bool:
        """Apply any scheduled cashflows for `day`; liquidate pro-rata if needed for withdrawals."""
        todays_flows = [cf for cf in account.cashflows if cf.day == day]
        if not todays_flows:
            return False

        for cf in todays_flows:
            if cf.amount >= 0.0:
                account.cash += cf.amount
                account.peak_nav = max(account.peak_nav, account.nav(market_state.prices))
            else:
                withdrawal = abs(cf.amount)
                nav = account.nav(market_state.prices)
                withdrawal = min(withdrawal, nav * 0.95)
                min_cash_after = account.ips.min_cash_weight * max(0.0, nav - withdrawal)
                needed_cash = max(0.0, withdrawal + min_cash_after - account.cash)

                if needed_cash > 0.0:
                    holdings_val = sum(
                        qty * market_state.prices[t]
                        for t, qty in account.holdings.items()
                        if qty > 0.0
                    )
                    if holdings_val > 0.0:
                        liq_frac = min(1.0, (needed_cash * 1.005) / holdings_val)
                        sell_orders = [
                            ProposedOrder(
                                account_id=account.account_id,
                                ticker=t,
                                side=OrderSide.SELL,
                                quantity=qty * liq_frac,
                                target_weight=0.0,
                                estimated_price=market_state.prices[t],
                            )
                            for t, qty in account.holdings.items()
                            if qty > 1e-8
                        ]
                        decisions = self.compliance_agent.validate_and_filter(
                            account, sell_orders, market_state, allow_turnover_override=True
                        )
                        self.fills.extend(self.execution_agent.execute(account, decisions, market_state))

                actual_withdraw = min(withdrawal, account.cash)
                account.cash -= actual_withdraw
                # Adjust peak_nav proportionally on withdrawal so drawdown isn't artificially inflated
                if nav > 0.0:
                    account.peak_nav *= max(0.05, (nav - actual_withdraw) / nav)

        return True

    def step_day(self, day: int, price_history: pd.DataFrame) -> MarketState:
        """Execute one full trading day across all client accounts."""
        market_state = self.market_agent.observe(day, price_history)

        for account in self.accounts:
            t0 = time.perf_counter()
            self.execution_agent.accrue_cash_yield(account)
            had_cashflow = self._handle_cashflows(account, day, market_state)

            proposed: List[ProposedOrder] = []
            approved_cnt = 0
            clipped_cnt = 0
            rejected_cnt = 0
            turnover_notional = 0.0

            if self.allocation_agent.needs_rebalance(
                account, market_state, prev_regime=self.prev_regime, force=had_cashflow
            ):
                proposed = self.allocation_agent.propose_orders(account, market_state)
                decisions = self.compliance_agent.validate_and_filter(
                    account, proposed, market_state, allow_turnover_override=had_cashflow
                )
                for d in decisions:
                    if d.status == DecisionStatus.APPROVED:
                        approved_cnt += 1
                    elif d.status == DecisionStatus.CLIPPED:
                        clipped_cnt += 1
                    else:
                        rejected_cnt += 1

                day_fills = self.execution_agent.execute(account, decisions, market_state)
                self.fills.extend(day_fills)
                turnover_notional = sum(f.quantity * f.exec_price for f in day_fills)

            # Independent end-of-day compliance & ledger verification
            breaches = self.compliance_agent.audit_account_state(account, market_state)
            self.execution_agent.verify_ledger(account, market_state.prices)

            nav = account.nav(market_state.prices)
            account.peak_nav = max(account.peak_nav, nav)
            dd = (nav / account.peak_nav - 1.0) if account.peak_nav > 0.0 else 0.0

            eq_weight = sum(
                (qty * market_state.prices[t]) / nav
                for t, qty in account.holdings.items()
                if qty > 0.0 and self.universe[t].asset_class == AssetClass.EQUITY
            ) if nav > 0.0 else 0.0

            self.snapshots.append(
                DailySnapshot(
                    day=day,
                    account_id=account.account_id,
                    nav=nav,
                    cash=account.cash,
                    cash_weight=(account.cash / nav) if nav > 0.0 else 1.0,
                    equity_weight=eq_weight,
                    drawdown=dd,
                    regime=market_state.regime,
                    proposed_orders=len(proposed),
                    approved_orders=approved_cnt,
                    clipped_orders=clipped_cnt,
                    rejected_orders=rejected_cnt,
                    breach_count=len(breaches),
                    turnover=(turnover_notional / nav) if nav > 0.0 else 0.0,
                )
            )
            self.decision_latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        self.prev_regime = market_state.regime
        return market_state

    def run_horizon(self, price_history: pd.DataFrame) -> Tuple[List[DailySnapshot], List[Fill]]:
        """Run the full multi-day simulation horizon."""
        for day in range(len(price_history)):
            self.step_day(day, price_history)
        return self.snapshots, self.fills
