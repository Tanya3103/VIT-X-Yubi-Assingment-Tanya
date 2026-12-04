"""Quantitative Portfolio Allocation Agent using constrained SLSQP optimization."""

from __future__ import annotations

import warnings
from typing import Dict, List
import numpy as np
from scipy.optimize import minimize

from src.core.enums import AssetClass, MarketRegime, OrderSide
from src.core.models import Asset, ClientAccount, MarketState, ProposedOrder


class AllocationAgent:
    """Proposes regime-adaptive, IPS-constrained target weights and rebalance orders."""

    def __init__(self, universe: Dict[str, Asset], turnover_penalty: float = 0.05, drift_cooldown_days: int = 5) -> None:
        self.universe = universe
        self.turnover_penalty = turnover_penalty
        self.drift_cooldown_days = drift_cooldown_days
        self._last_rebalance_day: Dict[str, int] = {}

    def _is_eligible(self, account: ClientAccount, ticker: str) -> bool:
        asset = self.universe[ticker]
        if asset.asset_class == AssetClass.CASH:
            return True
        ips = account.ips
        if ticker in ips.excluded_tickers:
            return False
        if asset.sector in ips.excluded_sectors:
            return False
        if ips.require_esg and asset.esg_restricted_flag:
            return False
        if asset.risk_tier > ips.max_risk_tier:
            return False
        return True

    def needs_rebalance(
        self,
        account: ClientAccount,
        market_state: MarketState,
        prev_regime: MarketRegime | None = None,
        force: bool = False,
    ) -> bool:
        """Determine whether an account requires rebalancing on the current day."""
        if force or market_state.day == 0 or not account.target_weights:
            return True

        nav = account.nav(market_state.prices)
        if nav <= 0.0:
            return False

        # Trigger on drawdown limit approach
        dd = nav / account.peak_nav - 1.0 if account.peak_nav > 0 else 0.0
        if dd <= account.ips.max_drawdown_limit * 0.85:
            return True

        # Trigger on regime shift into stressed markets
        if prev_regime is not None and prev_regime != market_state.regime:
            if market_state.regime in (MarketRegime.HIGH_VOL, MarketRegime.BEAR_DRAWDOWN):
                return True

        # Trigger on passive drift approaching any hard IPS boundary
        curr_w = account.weights(market_state.prices)
        if curr_w.get("CASH_USD", 0.0) < account.ips.min_cash_weight + 0.002:
            return True
        eq_w = sum(
            curr_w.get(t, 0.0)
            for t in market_state.tickers
            if self.universe[t].asset_class == AssetClass.EQUITY
        )
        if eq_w > account.ips.max_equity_weight - 0.002:
            return True
        for t in market_state.tickers:
            if t != "CASH_USD" and curr_w.get(t, 0.0) > account.ips.max_single_asset_weight - 0.002:
                return True

        # Trigger on weight drift (subject to cooldown to prevent daily churn)
        last_reb = self._last_rebalance_day.get(account.account_id, -999)
        if market_state.day - last_reb >= self.drift_cooldown_days:
            for t in market_state.tickers:
                if abs(curr_w.get(t, 0.0) - account.target_weights.get(t, 0.0)) >= account.ips.rebalance_threshold:
                    return True

        return False

    def compute_target_weights(self, account: ClientAccount, market_state: MarketState) -> Dict[str, float]:
        """Solve constrained mean-variance + turnover optimization for target weights."""
        tickers = market_state.tickers
        n = len(tickers)
        ips = account.ips
        prices = market_state.prices
        curr_w_map = account.weights(prices)
        curr_w = np.array([curr_w_map.get(t, 0.0) for t in tickers], dtype=float)

        mu = np.array([market_state.expected_returns[t] for t in tickers], dtype=float)
        cov = np.array(market_state.cov_matrix, dtype=float)

        # Regime & drawdown-aware risk aversion scaling
        nav = account.nav(prices)
        dd = nav / account.peak_nav - 1.0 if account.peak_nav > 0 else 0.0
        lam = 1.2
        if market_state.regime == MarketRegime.BULL:
            lam = 1.5
        elif market_state.regime == MarketRegime.HIGH_VOL:
            lam = 0.6
        elif market_state.regime == MarketRegime.BEAR_DRAWDOWN:
            lam = 0.3

        if dd <= ips.max_drawdown_limit * 0.85:
            lam *= 0.25

        eq_mask = np.array([1.0 if self.universe[t].asset_class == AssetClass.EQUITY else 0.0 for t in tickers])
        cash_idx = tickers.index("CASH_USD") if "CASH_USD" in tickers else -1

        # Operational safety buffers inside hard IPS bounds to absorb intra-day drift & fees
        eff_min_cash = min(0.95, ips.min_cash_weight + 0.005)
        eff_max_single = max(0.01, ips.max_single_asset_weight - 0.005)
        eff_max_equity = max(0.0, ips.max_equity_weight - 0.005)
        eff_max_vol = max(0.01, ips.max_portfolio_vol * 0.96)

        bounds = []
        for idx, t in enumerate(tickers):
            if idx == cash_idx:
                bounds.append((eff_min_cash, 1.0))
            elif not self._is_eligible(account, t):
                bounds.append((0.0, 0.0))
            else:
                bounds.append((0.0, eff_max_single))

        def objective(w: np.ndarray) -> float:
            port_var = float(w @ cov @ w)
            port_ret = float(mu @ w)
            turnover_pen = self.turnover_penalty * float(np.sum((w - curr_w) ** 2))
            return 0.5 * port_var - lam * port_ret + turnover_pen

        def objective_jac(w: np.ndarray) -> np.ndarray:
            return cov @ w - lam * mu + 2.0 * self.turnover_penalty * (w - curr_w)

        ones = np.ones(n, dtype=float)
        constraints = [
            {"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0), "jac": lambda w: ones},
            {"type": "ineq", "fun": lambda w: float(eff_max_equity - np.sum(w * eq_mask)), "jac": lambda w: -eq_mask},
            {
                "type": "ineq",
                "fun": lambda w: float(eff_max_vol**2 - (w @ cov @ w)),
                "jac": lambda w: -2.0 * (cov @ w),
            },
        ]

        # Feasible initial guess: mostly cash + eligible sovereign/low-vol assets
        w0 = np.zeros(n, dtype=float)
        if cash_idx >= 0:
            w0[cash_idx] = 1.0
        else:
            w0[:] = 1.0 / n

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Values in x were outside bounds", category=RuntimeWarning)
            res = minimize(
                objective,
                w0,
                method="SLSQP",
                jac=objective_jac,
                bounds=bounds,
                constraints=constraints,
                options={"maxiter": 80, "ftol": 1e-6},
            )

        if res.success and np.all(np.isfinite(res.x)):
            w_opt = np.clip(res.x, [b[0] for b in bounds], [b[1] for b in bounds])
            # Re-normalize into cash if tiny numerical residual exists
            if cash_idx >= 0:
                non_cash_sum = float(np.sum(w_opt) - w_opt[cash_idx])
                if non_cash_sum <= 1.0 - eff_min_cash + 1e-9:
                    w_opt[cash_idx] = max(eff_min_cash, 1.0 - non_cash_sum)
            s = float(np.sum(w_opt))
            if s > 0:
                w_opt /= s
            return {t: float(w_opt[i]) for i, t in enumerate(tickers)}

        # Deterministic inverse-volatility risk-parity fallback
        return self._risk_parity_fallback(account, market_state)

    def _risk_parity_fallback(self, account: ClientAccount, market_state: MarketState) -> Dict[str, float]:
        tickers = market_state.tickers
        ips = account.ips
        cov = np.array(market_state.cov_matrix, dtype=float)
        vols = np.sqrt(np.maximum(np.diag(cov), 1e-6))

        weights = {t: 0.0 for t in tickers}
        eligible = [
            (i, t)
            for i, t in enumerate(tickers)
            if t != "CASH_USD" and self._is_eligible(account, t)
        ]

        if not eligible:
            weights["CASH_USD"] = 1.0
            return weights

        inv_vols = np.array([1.0 / vols[i] for i, _ in eligible], dtype=float)
        inv_vols /= inv_vols.sum()

        avail = 1.0 - min(0.95, ips.min_cash_weight + 0.005)
        eff_max_single = max(0.01, ips.max_single_asset_weight - 0.005)
        eff_max_equity = max(0.0, ips.max_equity_weight - 0.005)
        eq_sum = 0.0
        for (idx, t), raw_w in zip(eligible, inv_vols):
            w = min(float(raw_w * avail), eff_max_single)
            if self.universe[t].asset_class == AssetClass.EQUITY:
                room = max(0.0, eff_max_equity - eq_sum)
                w = min(w, room)
                eq_sum += w
            weights[t] = w

        # Scale down uniformly if portfolio vol exceeds ceiling
        w_vec = np.array([weights[t] for t in tickers], dtype=float)
        port_vol = float(np.sqrt(max(0.0, w_vec @ cov @ w_vec)))
        if port_vol > ips.max_portfolio_vol * 0.96 and port_vol > 0:
            scale = (ips.max_portfolio_vol * 0.95 / port_vol)
            for t in tickers:
                if t != "CASH_USD":
                    weights[t] *= scale

        non_cash = sum(v for k, v in weights.items() if k != "CASH_USD")
        weights["CASH_USD"] = max(min(0.95, ips.min_cash_weight + 0.005), 1.0 - non_cash)
        return weights

    def propose_orders(self, account: ClientAccount, market_state: MarketState) -> List[ProposedOrder]:
        """Convert target weights into concrete BUY/SELL ProposedOrders."""
        self._last_rebalance_day[account.account_id] = market_state.day
        target_w = self.compute_target_weights(account, market_state)
        account.target_weights = target_w

        nav = account.nav(market_state.prices)
        if nav <= 0.0:
            return []

        orders: List[ProposedOrder] = []
        min_notional = max(50.0, nav * 0.001)
        curr_w = account.weights(market_state.prices)
        cash_below_floor = curr_w.get("CASH_USD", 0.0) < account.ips.min_cash_weight + 0.002

        for t in market_state.tickers:
            if t == "CASH_USD":
                continue
            price = market_state.prices[t]
            if price <= 0.0:
                continue
            curr_qty = account.holdings.get(t, 0.0)
            target_notional = target_w.get(t, 0.0) * nav
            curr_notional = curr_qty * price
            delta_notional = target_notional - curr_notional

            is_passive_excess = curr_w.get(t, 0.0) > account.ips.max_single_asset_weight - 0.002
            if abs(delta_notional) < min_notional and not (delta_notional < 0 and (is_passive_excess or cash_below_floor)):
                continue

            if delta_notional > 0:
                orders.append(
                    ProposedOrder(
                        account_id=account.account_id,
                        ticker=t,
                        side=OrderSide.BUY,
                        quantity=delta_notional / price,
                        target_weight=target_w.get(t, 0.0),
                        estimated_price=price,
                    )
                )
            else:
                sell_qty = min(curr_qty, abs(delta_notional) / price)
                if sell_qty > 1e-8:
                    orders.append(
                        ProposedOrder(
                            account_id=account.account_id,
                            ticker=t,
                            side=OrderSide.SELL,
                            quantity=sell_qty,
                            target_weight=target_w.get(t, 0.0),
                            estimated_price=price,
                        )
                    )

        return orders
