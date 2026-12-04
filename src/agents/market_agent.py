"""Point-in-time Market Intelligence & Regime Detection Agent."""

from __future__ import annotations

from typing import Dict, List
import numpy as np
import pandas as pd

from src.core.enums import AssetClass, MarketRegime
from src.core.exceptions import InvalidMarketDataError
from src.core.models import Asset, MarketState


class MarketAgent:
    """Produces point-in-time MarketState without look-ahead bias."""

    def __init__(self, universe: Dict[str, Asset], ewma_lambda: float = 0.94, shrinkage: float = 0.15) -> None:
        self.universe = universe
        self.ewma_lambda = ewma_lambda
        self.shrinkage = shrinkage

    def observe(self, day: int, price_history: pd.DataFrame) -> MarketState:
        """Analyze market history strictly up to `day` (inclusive)."""
        if day < 0 or day >= len(price_history):
            raise InvalidMarketDataError(f"Day {day} out of bounds for price history of length {len(price_history)}")

        # Strict point-in-time slice: no future data visible (cap lookback at 126 days for O(1) EWMA)
        if price_history.iloc[0].isna().any() or (price_history.iloc[0] <= 0).any():
            raise InvalidMarketDataError("Initial day (day=0) contains missing or non-positive prices.")
        start_idx = max(0, day - 126)
        hist = price_history.iloc[start_idx : day + 1].copy()
        tickers = list(hist.columns)

        # Sanitize stale/NaN/non-positive ticks via forward-fill (and bfill if window start was NaN)
        hist = hist.replace([np.inf, -np.inf], np.nan)
        hist = hist.where(hist > 0.0).ffill().bfill()

        latest_prices = {t: float(hist[t].iloc[-1]) for t in tickers}
        n = len(tickers)

        if day < 2:
            # Cold-start: use universe priors for covariance & expected returns
            cov = np.diag([max(1e-6, self.universe[t].base_vol ** 2) for t in tickers])
            exp_ret = {t: self.universe[t].base_return + self.universe[t].annual_yield for t in tickers}
            return MarketState(
                day=day,
                tickers=tickers,
                prices=latest_prices,
                expected_returns=exp_ret,
                cov_matrix=cov.tolist(),
                regime=MarketRegime.NORMAL,
                market_vol=0.12,
                market_drawdown=0.0,
            )

        log_rets = np.log(hist / hist.shift(1)).dropna()
        ret_mat = log_rets.to_numpy(dtype=float)

        # EWMA covariance matrix (annualized)
        weights = np.array([(1.0 - self.ewma_lambda) * (self.ewma_lambda ** i) for i in range(len(ret_mat) - 1, -1, -1)])
        weights /= weights.sum()
        mean_r = np.average(ret_mat, axis=0, weights=weights)
        centered = ret_mat - mean_r
        cov_sample = (centered.T * weights) @ centered * 252.0

        # Shrinkage toward diagonal variance matrix for numerical stability
        diag_cov = np.diag(np.diag(cov_sample))
        cov_shrunk = (1.0 - self.shrinkage) * cov_sample + self.shrinkage * diag_cov
        # Ensure cash has zero variance and matrix is PSD
        for idx, t in enumerate(tickers):
            if self.universe[t].asset_class == AssetClass.CASH:
                cov_shrunk[idx, :] = 0.0
                cov_shrunk[:, idx] = 0.0
                cov_shrunk[idx, idx] = 1e-8
            else:
                cov_shrunk[idx, idx] = max(cov_shrunk[idx, idx], 1e-5)

        # Blend sample annualized return with universe prior (James-Stein style shrinkage)
        exp_ret: Dict[str, float] = {}
        for idx, t in enumerate(tickers):
            a = self.universe[t]
            prior = a.base_return + a.annual_yield
            if a.asset_class == AssetClass.CASH:
                exp_ret[t] = a.annual_yield
            else:
                sample_ann = float(mean_r[idx] * 252.0)
                exp_ret[t] = float(0.25 * sample_ann + 0.75 * prior)

        # Equity-weighted market proxy for regime classification
        eq_tickers = [t for t in tickers if self.universe[t].asset_class == AssetClass.EQUITY]
        if eq_tickers:
            eq_rets = log_rets[eq_tickers].mean(axis=1)
            win_21 = eq_rets.iloc[-min(21, len(eq_rets)):]
            market_vol = float(win_21.std(ddof=1) * np.sqrt(252.0)) if len(win_21) > 1 else 0.14
            ret_21 = float(win_21.sum())

            eq_index = (1.0 + eq_rets).cumprod()
            win_63 = eq_index.iloc[-min(63, len(eq_index)):]
            peak_63 = float(win_63.max())
            market_dd = float(win_63.iloc[-1] / peak_63 - 1.0) if peak_63 > 0 else 0.0
        else:
            market_vol = 0.05
            ret_21 = 0.0
            market_dd = 0.0

        if market_dd <= -0.10:
            regime = MarketRegime.BEAR_DRAWDOWN
        elif market_vol >= 0.25:
            regime = MarketRegime.HIGH_VOL
        elif ret_21 > 0.02 and market_vol < 0.15:
            regime = MarketRegime.BULL
        else:
            regime = MarketRegime.NORMAL

        return MarketState(
            day=day,
            tickers=tickers,
            prices=latest_prices,
            expected_returns=exp_ret,
            cov_matrix=cov_shrunk.tolist(),
            regime=regime,
            market_vol=market_vol,
            market_drawdown=min(0.0, market_dd),
        )
