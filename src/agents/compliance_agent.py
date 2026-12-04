"""Deterministic Compliance & Suitability Guardrail Agent (Hard Gatekeeper)."""

from __future__ import annotations

from typing import Dict, List, Tuple
import numpy as np

from src.core.enums import (
    AssetClass,
    DecisionStatus,
    MarketRegime,
    OrderSide,
    ViolationCode,
)
from src.core.exceptions import ComplianceBreachError
from src.core.models import (
    Asset,
    ClientAccount,
    ComplianceDecision,
    MarketState,
    ProposedOrder,
)


class ComplianceAgent:
    """Zero-trust pre-trade and post-trade compliance validator."""

    def __init__(self, universe: Dict[str, Asset], strict: bool = True) -> None:
        self.universe = universe
        self.strict = strict

    @staticmethod
    def _estimate_cost(notional: float, regime: MarketRegime) -> float:
        if notional <= 0.0:
            return 0.0
        slippage_bps = 0.0008 if regime in (MarketRegime.HIGH_VOL, MarketRegime.BEAR_DRAWDOWN) else 0.0002
        commission = max(1.0, notional * 0.0005)
        return commission + notional * slippage_bps

    def _check_buy_eligibility(self, account: ClientAccount, ticker: str) -> List[ViolationCode]:
        asset = self.universe[ticker]
        ips = account.ips
        violations: List[ViolationCode] = []
        if ticker in ips.excluded_tickers:
            violations.append(ViolationCode.EXCLUDED_TICKER)
        if asset.sector in ips.excluded_sectors:
            violations.append(ViolationCode.EXCLUDED_SECTOR)
        if ips.require_esg and asset.esg_restricted_flag:
            violations.append(ViolationCode.ESG_VIOLATION)
        if asset.risk_tier > ips.max_risk_tier:
            violations.append(ViolationCode.UNSUITABLE_RISK_TIER)
        return violations

    def validate_and_filter(
        self,
        account: ClientAccount,
        orders: List[ProposedOrder],
        market_state: MarketState,
        allow_turnover_override: bool = False,
    ) -> List[ComplianceDecision]:
        """Validate, clip, or reject orders so post-trade state has 0 breaches."""
        if not orders:
            return []

        prices = market_state.prices
        ips = account.ips
        nav = account.nav(prices)
        if nav <= 0.0:
            return [
                ComplianceDecision(
                    order=o,
                    status=DecisionStatus.REJECTED,
                    approved_quantity=0.0,
                    violations=[ViolationCode.NEGATIVE_CASH],
                    reason="Account NAV <= 0",
                )
                for o in orders
            ]

        # Working copies for sequential pre-trade simulation
        sim_holdings: Dict[str, float] = dict(account.holdings)
        sim_cash: float = account.cash
        decisions: List[ComplianceDecision] = []

        sells = [o for o in orders if o.side == OrderSide.SELL]
        buys = [o for o in orders if o.side == OrderSide.BUY]

        # 1. Process SELL orders first (liquidation / de-risking)
        for o in sells:
            price = prices.get(o.ticker, 0.0)
            if price <= 0.0 or not np.isfinite(price):
                decisions.append(
                    ComplianceDecision(
                        order=o,
                        status=DecisionStatus.REJECTED,
                        approved_quantity=0.0,
                        violations=[ViolationCode.INVALID_PRICE],
                        reason="Invalid or non-positive market price",
                    )
                )
                continue

            held = sim_holdings.get(o.ticker, 0.0)
            if held <= 1e-10:
                decisions.append(
                    ComplianceDecision(
                        order=o,
                        status=DecisionStatus.REJECTED,
                        approved_quantity=0.0,
                        violations=[ViolationCode.INSUFFICIENT_HOLDINGS],
                        reason="Cannot sell asset with zero holdings (no shorting)",
                    )
                )
                continue

            qty = min(o.quantity, held)
            status = DecisionStatus.APPROVED if abs(qty - o.quantity) < 1e-9 else DecisionStatus.CLIPPED
            viols = [] if status == DecisionStatus.APPROVED else [ViolationCode.INSUFFICIENT_HOLDINGS]
            notional = qty * price
            cost = self._estimate_cost(notional, market_state.regime)
            sim_holdings[o.ticker] = held - qty
            sim_cash += notional - cost
            decisions.append(
                ComplianceDecision(
                    order=o,
                    status=status,
                    approved_quantity=qty,
                    violations=viols,
                    reason="Compliant sell" if status == DecisionStatus.APPROVED else "Clipped to available holdings",
                )
            )

        # 2. Process BUY orders with suitability, concentration, cash-floor, turnover, and vol guards
        curr_eq_val = sum(
            sim_holdings.get(t, 0.0) * prices[t]
            for t in market_state.tickers
            if self.universe[t].asset_class == AssetClass.EQUITY
        )

        buy_candidates: List[Tuple[ProposedOrder, float, List[ViolationCode]]] = []
        for o in buys:
            price = prices.get(o.ticker, 0.0)
            if price <= 0.0 or not np.isfinite(price):
                decisions.append(
                    ComplianceDecision(
                        order=o,
                        status=DecisionStatus.REJECTED,
                        approved_quantity=0.0,
                        violations=[ViolationCode.INVALID_PRICE],
                        reason="Invalid market price",
                    )
                )
                continue

            viols = self._check_buy_eligibility(account, o.ticker)
            if viols:
                decisions.append(
                    ComplianceDecision(
                        order=o,
                        status=DecisionStatus.REJECTED,
                        approved_quantity=0.0,
                        violations=viols,
                        reason=f"Ineligible asset: {[v.value for v in viols]}",
                    )
                )
                continue

            qty = o.quantity
            order_viols: List[ViolationCode] = []

            # Single-asset concentration cap
            held_val = sim_holdings.get(o.ticker, 0.0) * price
            max_asset_val = ips.max_single_asset_weight * nav
            room_asset = max(0.0, max_asset_val - held_val)
            if qty * price > room_asset:
                qty = room_asset / price
                order_viols.append(ViolationCode.SINGLE_ASSET_CAP)

            # Equity class cap
            if self.universe[o.ticker].asset_class == AssetClass.EQUITY:
                room_eq = max(0.0, ips.max_equity_weight * nav - curr_eq_val)
                if qty * price > room_eq:
                    qty = room_eq / price
                    order_viols.append(ViolationCode.EQUITY_CAP)
                curr_eq_val += qty * price

            if qty <= 1e-9:
                decisions.append(
                    ComplianceDecision(
                        order=o,
                        status=DecisionStatus.REJECTED,
                        approved_quantity=0.0,
                        violations=order_viols or [ViolationCode.SINGLE_ASSET_CAP],
                        reason="No remaining concentration headroom",
                    )
                )
                continue

            buy_candidates.append((o, qty, order_viols))

        # Cash-floor guard across all remaining BUY candidates
        total_buy_notional = sum(qty * prices[o.ticker] for o, qty, _ in buy_candidates)
        est_total_buy_cost = sum(
            self._estimate_cost(qty * prices[o.ticker], market_state.regime)
            for o, qty, _ in buy_candidates
        )
        min_cash_abs = ips.min_cash_weight * nav * 1.0005  # tiny buffer for post-fee rounding
        available_cash_for_buys = max(0.0, sim_cash - min_cash_abs)

        cash_scale = 1.0
        if total_buy_notional + est_total_buy_cost > available_cash_for_buys and total_buy_notional > 0.0:
            cash_scale = max(0.0, available_cash_for_buys / (total_buy_notional + est_total_buy_cost))

        # Turnover cap guard
        sell_notional = sum(d.approved_quantity * prices[d.order.ticker] for d in decisions if d.order.side == OrderSide.SELL)
        turnover_scale = 1.0
        if not allow_turnover_override:
            max_turnover_notional = ips.max_daily_turnover * nav
            remaining_turnover = max(0.0, max_turnover_notional - sell_notional)
            scaled_buy_notional = total_buy_notional * cash_scale
            if scaled_buy_notional > remaining_turnover and scaled_buy_notional > 0.0:
                turnover_scale = remaining_turnover / scaled_buy_notional

        final_scale = cash_scale * turnover_scale

        for o, qty, order_viols in buy_candidates:
            final_qty = qty * final_scale
            if cash_scale < 1.0 - 1e-9:
                order_viols.append(ViolationCode.CASH_FLOOR_BREACH)
            if turnover_scale < 1.0 - 1e-9:
                order_viols.append(ViolationCode.TURNOVER_CAP)

            if final_qty <= 1e-9:
                decisions.append(
                    ComplianceDecision(
                        order=o,
                        status=DecisionStatus.REJECTED,
                        approved_quantity=0.0,
                        violations=order_viols,
                        reason="Blocked to preserve cash floor or turnover cap",
                    )
                )
                continue

            status = (
                DecisionStatus.APPROVED
                if abs(final_qty - o.quantity) < 1e-7 and not order_viols
                else DecisionStatus.CLIPPED
            )
            sim_holdings[o.ticker] = sim_holdings.get(o.ticker, 0.0) + final_qty
            notional = final_qty * prices[o.ticker]
            sim_cash -= notional + self._estimate_cost(notional, market_state.regime)

            decisions.append(
                ComplianceDecision(
                    order=o,
                    status=status,
                    approved_quantity=final_qty,
                    violations=list(dict.fromkeys(order_viols)),
                    reason="Compliant buy" if status == DecisionStatus.APPROVED else "Clipped by compliance guardrail",
                )
            )

        # 3. Ex-ante portfolio volatility check on projected holdings
        proj_nav = sim_cash + sum(sim_holdings.get(t, 0.0) * prices[t] for t in market_state.tickers if t != "CASH_USD")
        if proj_nav > 0:
            w_proj = np.array(
                [
                    (sim_cash / proj_nav) if t == "CASH_USD" else (sim_holdings.get(t, 0.0) * prices[t] / proj_nav)
                    for t in market_state.tickers
                ],
                dtype=float,
            )
            cov = np.array(market_state.cov_matrix, dtype=float)
            proj_vol = float(np.sqrt(max(0.0, w_proj @ cov @ w_proj)))
            if proj_vol > ips.max_portfolio_vol * 1.02:
                # Reject risky BUY decisions if projected vol exceeds ceiling
                adjusted: List[ComplianceDecision] = []
                for d in decisions:
                    if d.order.side == OrderSide.BUY and d.approved_quantity > 0 and self.universe[d.order.ticker].risk_tier >= 3:
                        adjusted.append(
                            ComplianceDecision(
                                order=d.order,
                                status=DecisionStatus.REJECTED,
                                approved_quantity=0.0,
                                violations=list(dict.fromkeys(d.violations + [ViolationCode.VOLATILITY_CEILING])),
                                reason="Rejected to enforce portfolio volatility ceiling",
                            )
                        )
                    else:
                        adjusted.append(d)
                decisions = adjusted

        return [next(d for d in decisions if d.order is o) for o in orders]

    def audit_account_state(self, account: ClientAccount, market_state: MarketState) -> List[ViolationCode]:
        """Independently audit current account holdings against all hard IPS invariants."""
        prices = market_state.prices
        ips = account.ips
        nav = account.nav(prices)
        breaches: List[ViolationCode] = []

        if account.cash < -1e-6:
            breaches.append(ViolationCode.NEGATIVE_CASH)

        if nav <= 0.0:
            return breaches

        if account.cash / nav < ips.min_cash_weight - 1e-4:
            breaches.append(ViolationCode.CASH_FLOOR_BREACH)

        eq_weight = 0.0
        for t, qty in account.holdings.items():
            if qty < -1e-8:
                breaches.append(ViolationCode.INSUFFICIENT_HOLDINGS)
            if qty <= 1e-9 or t == "CASH_USD":
                continue
            asset = self.universe[t]
            w = (qty * prices[t]) / nav
            if t in ips.excluded_tickers:
                breaches.append(ViolationCode.EXCLUDED_TICKER)
            if asset.sector in ips.excluded_sectors:
                breaches.append(ViolationCode.EXCLUDED_SECTOR)
            if ips.require_esg and asset.esg_restricted_flag:
                breaches.append(ViolationCode.ESG_VIOLATION)
            if asset.risk_tier > ips.max_risk_tier:
                breaches.append(ViolationCode.UNSUITABLE_RISK_TIER)
            if w > ips.max_single_asset_weight + 1e-3:
                breaches.append(ViolationCode.SINGLE_ASSET_CAP)
            if asset.asset_class == AssetClass.EQUITY:
                eq_weight += w

        if eq_weight > ips.max_equity_weight + 1e-3:
            breaches.append(ViolationCode.EQUITY_CAP)

        if self.strict and breaches:
            raise ComplianceBreachError(
                f"Account {account.account_id} breached IPS on day {market_state.day}: {[b.value for b in breaches]}"
            )
        return breaches
