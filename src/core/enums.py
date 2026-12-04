"""Domain enumerations for the Autonomous Portfolio Management System."""

from enum import Enum


class RiskProfile(str, Enum):
    """Client risk tolerance classification."""

    CONSERVATIVE = "CONSERVATIVE"
    MODERATELY_CONSERVATIVE = "MODERATELY_CONSERVATIVE"
    BALANCED = "BALANCED"
    GROWTH = "GROWTH"
    AGGRESSIVE = "AGGRESSIVE"


class AssetClass(str, Enum):
    """Broad asset class taxonomy."""

    EQUITY = "EQUITY"
    SOVEREIGN_BOND = "SOVEREIGN_BOND"
    CORP_BOND = "CORP_BOND"
    HIGH_YIELD = "HIGH_YIELD"
    COMMODITY = "COMMODITY"
    CASH = "CASH"


class MarketRegime(str, Enum):
    """Point-in-time market regime classification."""

    BULL = "BULL"
    NORMAL = "NORMAL"
    HIGH_VOL = "HIGH_VOL"
    BEAR_DRAWDOWN = "BEAR_DRAWDOWN"


class OrderSide(str, Enum):
    """Trade direction."""

    BUY = "BUY"
    SELL = "SELL"


class DecisionStatus(str, Enum):
    """Compliance gatekeeper decision outcome."""

    APPROVED = "APPROVED"
    CLIPPED = "CLIPPED"
    REJECTED = "REJECTED"


class ViolationCode(str, Enum):
    """Deterministic compliance & suitability rule identifiers."""

    EXCLUDED_TICKER = "EXCLUDED_TICKER"
    EXCLUDED_SECTOR = "EXCLUDED_SECTOR"
    ESG_VIOLATION = "ESG_VIOLATION"
    UNSUITABLE_RISK_TIER = "UNSUITABLE_RISK_TIER"
    SINGLE_ASSET_CAP = "SINGLE_ASSET_CAP"
    EQUITY_CAP = "EQUITY_CAP"
    CASH_FLOOR_BREACH = "CASH_FLOOR_BREACH"
    INSUFFICIENT_HOLDINGS = "INSUFFICIENT_HOLDINGS"
    NEGATIVE_CASH = "NEGATIVE_CASH"
    TURNOVER_CAP = "TURNOVER_CAP"
    VOLATILITY_CEILING = "VOLATILITY_CEILING"
    INVALID_PRICE = "INVALID_PRICE"
