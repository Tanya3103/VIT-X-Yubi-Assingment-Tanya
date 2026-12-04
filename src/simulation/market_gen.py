"""Regime-switching correlated market generator and out-of-sample loader."""

from __future__ import annotations

from typing import Dict, List
import numpy as np
import pandas as pd

from src.core.enums import AssetClass, MarketRegime
from src.core.models import Asset


# Markov transition matrix over [BULL, NORMAL, HIGH_VOL, BEAR_DRAWDOWN]
_REGIMES: List[MarketRegime] = [
    MarketRegime.BULL,
    MarketRegime.NORMAL,
    MarketRegime.HIGH_VOL,
    MarketRegime.BEAR_DRAWDOWN,
]
_TRANSITION_MATRIX = np.array(
    [
        [0.94, 0.05, 0.01, 0.00],  # BULL
        [0.04, 0.91, 0.04, 0.01],  # NORMAL
        [0.01, 0.10, 0.82, 0.07],  # HIGH_VOL
        [0.00, 0.06, 0.12, 0.82],  # BEAR_DRAWDOWN
    ],
    dtype=float,
)


def _build_correlation_matrix(assets: List[Asset], regime: MarketRegime) -> np.ndarray:
    """Construct a realistic positive-definite correlation matrix per regime."""
    n = len(assets)
    corr = np.eye(n, dtype=float)
    equity_corr = 0.88 if regime in (MarketRegime.HIGH_VOL, MarketRegime.BEAR_DRAWDOWN) else 0.65
    bond_equity_corr = 0.25 if regime == MarketRegime.BEAR_DRAWDOWN else -0.25

    for i in range(n):
        for j in range(i + 1, n):
            ai, aj = assets[i], assets[j]
            if ai.asset_class == AssetClass.CASH or aj.asset_class == AssetClass.CASH:
                c = 0.0
            elif ai.asset_class == AssetClass.EQUITY and aj.asset_class == AssetClass.EQUITY:
                c = equity_corr
            elif (
                ai.asset_class in (AssetClass.SOVEREIGN_BOND, AssetClass.CORP_BOND)
                and aj.asset_class in (AssetClass.SOVEREIGN_BOND, AssetClass.CORP_BOND)
            ):
                c = 0.60
            elif (
                (ai.asset_class == AssetClass.EQUITY and aj.asset_class == AssetClass.SOVEREIGN_BOND)
                or (aj.asset_class == AssetClass.EQUITY and ai.asset_class == AssetClass.SOVEREIGN_BOND)
            ):
                c = bond_equity_corr
            elif ai.asset_class == AssetClass.COMMODITY or aj.asset_class == AssetClass.COMMODITY:
                c = 0.10
            else:
                c = 0.30
            corr[i, j] = c
            corr[j, i] = c

    # Ensure strict positive-definiteness via tiny eigenvalue floor
    eigvals, eigvecs = np.linalg.eigh(corr)
    eigvals = np.maximum(eigvals, 1e-4)
    corr = eigvecs @ np.diag(eigvals) @ eigvecs.T
    d = np.sqrt(np.diag(corr))
    corr = corr / np.outer(d, d)
    return corr


def generate_market_prices(
    universe: Dict[str, Asset],
    num_days: int = 504,
    seed: int = 42,
    adversarial: bool = False,
) -> pd.DataFrame:
    """Generate a correlated, regime-switching multi-asset price path.

    Args:
        universe: Mapping of ticker -> Asset.
        num_days: Number of trading days to simulate (default 504 = 2 years).
        seed: Random seed for full reproducibility.
        adversarial: If True, injects a -15% flash crash, 3x vol spike, and
            correlation-to-1 stress window.

    Returns:
        DataFrame indexed by day (0..num_days-1) with columns = universe tickers.
    """
    rng = np.random.default_rng(seed)
    tickers = list(universe.keys())
    assets = [universe[t] for t in tickers]
    n = len(assets)

    prices = np.ones((num_days, n), dtype=float) * 100.0
    for j, a in enumerate(assets):
        if a.asset_class == AssetClass.CASH:
            prices[0, j] = 1.0

    cholesky_by_regime = {
        r: np.linalg.cholesky(_build_correlation_matrix(assets, r))
        for r in _REGIMES
    }

    regime_idx = 1  # Start in NORMAL
    dt = 1.0 / 252.0

    for t in range(1, num_days):
        regime = _REGIMES[regime_idx]
        chol = cholesky_by_regime[regime]

        # Student-t (df=6) innovations scaled to unit variance for realistic fat tails
        raw_t = rng.standard_t(df=6, size=n) / np.sqrt(6.0 / 4.0)
        z = chol @ raw_t

        vol_mult = 1.0
        drift_adj = 0.0
        if regime == MarketRegime.BULL:
            vol_mult = 0.85
            drift_adj = 0.04
        elif regime == MarketRegime.HIGH_VOL:
            vol_mult = 1.85
            drift_adj = -0.04
        elif regime == MarketRegime.BEAR_DRAWDOWN:
            vol_mult = 2.20
            drift_adj = -0.22

        # Adversarial shock windows
        shock_equity = 0.0
        if adversarial:
            if 180 <= t <= 182:
                # 3-day -15% equity flash crash + correlation-to-1
                vol_mult = 3.0
                shock_equity = -0.052
            elif 340 <= t <= 360:
                # 21-day stagflation / rate-shock drawdown
                vol_mult = 2.4
                drift_adj = -0.28

        for j, a in enumerate(assets):
            if a.asset_class == AssetClass.CASH:
                # Cash accrues daily risk-free yield monotonically
                prices[t, j] = prices[t - 1, j] * (1.0 + a.annual_yield * dt)
                continue

            ann_ret = a.base_return + a.annual_yield
            if a.asset_class == AssetClass.EQUITY:
                ann_ret += drift_adj
            elif a.asset_class == AssetClass.HIGH_YIELD:
                ann_ret += 0.5 * drift_adj
            elif a.asset_class == AssetClass.COMMODITY and regime == MarketRegime.BEAR_DRAWDOWN:
                ann_ret += 0.05

            ann_vol = a.base_vol * vol_mult
            daily_ret = (ann_ret - 0.5 * ann_vol**2) * dt + ann_vol * np.sqrt(dt) * z[j]
            if adversarial and a.asset_class == AssetClass.EQUITY and shock_equity != 0.0:
                daily_ret += shock_equity

            prices[t, j] = max(0.01, prices[t - 1, j] * np.exp(daily_ret))

        regime_idx = int(rng.choice(len(_REGIMES), p=_TRANSITION_MATRIX[regime_idx]))

    return pd.DataFrame(prices, columns=tickers)


def load_market_prices_csv(path: str) -> pd.DataFrame:
    """Load an external out-of-sample market price CSV indexed by trading day."""
    df = pd.read_csv(path)
    if "day" in df.columns:
        df = df.set_index("day")
    return df.astype(float)
