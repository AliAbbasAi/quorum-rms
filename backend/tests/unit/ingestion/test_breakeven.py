"""Breakeven (scratch) rule, D-035, on values from Ali's real history (fees ~0.08% of notional)."""

from __future__ import annotations

from quorum.ingestion.canonicalize import classify_outcome


def test_with_a_stop_uses_r() -> None:
    assert classify_outcome(4.0, risk_amount=50, notional=1000, fees=2) == "scratch"  # <= 0.1R = 5
    assert classify_outcome(6.0, risk_amount=50, notional=1000, fees=2) == "win"


def test_without_a_stop_uses_the_trades_own_fees() -> None:
    # real trade: net +1.00 after 2.14 of fees on 2,680.58 notional -> a small win, not breakeven
    assert classify_outcome(1.0, None, 2680.58, fees=2.14) == "win"
    # real trade: net -0.0926 after 0.0956 of fees: within 25% of fees? no (0.0239) -> loss
    assert classify_outcome(-0.0926, None, 119.604, fees=0.0956) == "loss"
    assert classify_outcome(0.02, None, 119.604, fees=0.0956) == "scratch"  # 0.02 <= 0.0239


def test_without_stop_or_fees_uses_two_basis_points_of_notional() -> None:
    assert classify_outcome(0.19, None, 1000) == "scratch"  # <= 0.02% x 1,000 = 0.2
    assert classify_outcome(-0.21, None, 1000) == "loss"
