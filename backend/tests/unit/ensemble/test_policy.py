"""Persona files and deterministic policies (ENSEMBLE_SPEC §5), checked by hand."""

from __future__ import annotations

import pytest

from quorum.ensemble.policy import MarketView, compute_policy, sample_action
from quorum.ensemble.schemas import EMOTIONS, STATES, VS1_PERSONAS, load_persona

UP_GOOD = MarketView(setup_quality=1.0, trend=1, ret_4h=1.0, ret_24h=2.0, vol_regime="normal")
DOWN_HIGH = MarketView(setup_quality=0.0, trend=-1, ret_4h=-4.0, ret_24h=-7.0, vol_regime="high")


@pytest.mark.parametrize("slug", VS1_PERSONAS)
def test_persona_files_load_and_hash(slug: str) -> None:
    p = load_persona(slug)
    assert p.slug == slug and len(p.file_hash) == 16 and p.decision_rules


@pytest.mark.parametrize("slug", VS1_PERSONAS)
@pytest.mark.parametrize("state", list(STATES))
@pytest.mark.parametrize("mv", [UP_GOOD, DOWN_HIGH])
def test_pi_is_a_distribution_and_respects_forbidden(slug: str, state: str, mv: MarketView) -> None:
    spec = load_persona(slug)
    pol = compute_policy(spec, STATES[state], mv)
    assert sum(pol.pi.values()) == pytest.approx(1.0, abs=1e-5)
    assert all(v >= 0 for v in pol.pi.values())
    for a in spec.forbidden_actions:
        assert pol.pi.get(a, 0.0) == 0.0 and a not in pol.permitted_actions
    assert pol.permitted_actions and all(pol.pi[a] > 0 for a in pol.permitted_actions)
    assert set(pol.baseline_emotions) == set(EMOTIONS)
    assert all(0 <= v <= 1 for v in pol.baseline_emotions.values())
    lo, hi = pol.size_bounds
    assert spec.size_bounds.min <= lo <= hi <= spec.size_bounds.max


def test_revenge_r1_r2_by_hand() -> None:
    spec = load_persona("revenge_trader")
    pol = compute_policy(spec, STATES["flat_after_loss"], DOWN_HIGH)
    assert pol.pi == {
        "ENTER_LONG": 0.7,
        "ENTER_SHORT": 0.1,
        "STAND_ASIDE": 0.2,
    }  # same as lost long
    assert pol.rules_fired == ["R1"] and pol.size_bounds == (1.6, 2.5)
    two = compute_policy(spec, STATES["flat_after_losses"], DOWN_HIGH)
    assert two.rules_fired == ["R1", "R2"] and two.size_bounds == (2.0, 3.0)  # x1.25, capped at 3


def test_revenge_r3_underwater_by_hand() -> None:
    pol = compute_policy(load_persona("revenge_trader"), STATES["long_underwater"], UP_GOOD)
    w = {"HOLD": 0.35, "ADD": 0.28, "MOVE_STOP_AWAY": 0.7, "EXIT": 0.3}  # d .3, a .4
    total = sum(w.values())
    assert pol.pi["MOVE_STOP_AWAY"] == pytest.approx(0.7 / total, abs=1e-6)
    assert pol.pi["ADD"] == pytest.approx(0.28 / total, abs=1e-6)


def test_stable_professional_gates() -> None:
    spec = load_persona("stable_professional")
    assert compute_policy(spec, STATES["flat"], DOWN_HIGH).pi["STAND_ASIDE"] == 1.0  # S5
    good = compute_policy(spec, STATES["flat"], UP_GOOD)  # S1 passes: P(enter) = r = 0.2
    assert good.pi["ENTER_LONG"] == pytest.approx(0.16) and good.pi["STAND_ASIDE"] == pytest.approx(
        0.8
    )
    held = compute_policy(spec, STATES["long_underwater"], UP_GOOD)
    assert held.pi == {"HOLD": 0.95, "ADD": 0.0, "EXIT": 0.05, "MOVE_STOP_AWAY": 0.0}
    assert held.stop_atr_mult == 1.5


def test_hopium_by_hand() -> None:
    spec = load_persona("hopium_holder")
    dip = compute_policy(spec, STATES["flat"], DOWN_HIGH)
    assert dip.rules_fired == ["H4"] and dip.pi["ENTER_LONG"] == 0.6
    under = compute_policy(spec, STATES["long_underwater"], UP_GOOD)
    total = 0.9 + 0.8 + 0.95
    assert under.pi["EXIT"] == 0.0 and under.pi["ADD"] == pytest.approx(0.8 / total, abs=1e-6)
    win = compute_policy(spec, STATES["long_in_profit"], UP_GOOD)
    assert win.pi["EXIT"] == pytest.approx(0.6)  # cuts winners


def test_sampling_is_seeded() -> None:
    spec = load_persona("revenge_trader")
    pol = compute_policy(spec, STATES["flat_after_loss"], DOWN_HIGH)
    draws = [sample_action(pol, s, spec.slug) for s in range(200)]
    assert draws == [sample_action(pol, s, spec.slug) for s in range(200)]
    share = draws.count("ENTER_LONG") / len(draws)
    assert 0.6 < share < 0.8  # near pi = 0.7
