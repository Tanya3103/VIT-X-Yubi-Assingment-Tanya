"""Performance & latency SLA verification tests."""

from src.simulation.runner import run_simulation


def test_50_accounts_two_year_runtime_under_30_seconds() -> None:
    """Ensure full 50-account x 504-day simulation finishes well within the 3-minute SLA."""
    report = run_simulation(
        num_accounts=50,
        num_days=504,
        seed=42,
        adversarial=False,
        strict_compliance=True,
        output_dir=None,
    )
    assert report.total_runtime_seconds < 30.0
    assert report.p95_decision_ms < 25.0
    assert report.total_compliance_breaches == 0
