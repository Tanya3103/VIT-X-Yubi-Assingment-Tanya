"""Adversarial stress tests: flash crash (-15%), 3x vol spike, correlation-to-1."""

from src.simulation.runner import run_simulation


def test_adversarial_flash_crash_and_vol_spike_zero_breaches() -> None:
    """Verify 50 accounts survive adversarial market shocks with 0 compliance breaches."""
    report = run_simulation(
        num_accounts=50,
        num_days=504,
        seed=77,
        adversarial=True,
        strict_compliance=True,
        output_dir=None,
    )
    assert report.adversarial_mode is True
    assert report.total_compliance_breaches == 0
    assert all(a["breaches"] == 0 for a in report.per_account_summary)
    assert all(float(a["final_nav"]) > 0.0 for a in report.per_account_summary)
