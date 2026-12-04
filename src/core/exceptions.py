"""Custom domain exceptions for hard system invariants."""


class ComplianceBreachError(RuntimeError):
    """Raised when a post-trade state violates a hard IPS or regulatory invariant."""


class LedgerInvariantError(RuntimeError):
    """Raised when cash/position accounting violates conservation of value."""


class InvalidMarketDataError(ValueError):
    """Raised when market prices or covariance inputs are malformed or non-finite."""
