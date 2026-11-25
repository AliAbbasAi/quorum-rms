from __future__ import annotations

import pytest

from quorum.engine.behavioral.features import compute_features
from quorum.engine.behavioral.indices import compute_indices, scale
from tests.builders import Spec, ctx
from tests.unit.behavioral.test_features import alternating, synth


@pytest.mark.parametrize(
    ("v", "a", "b", "expected"),
    [(0.25, 0.0, 0.5, 0.5), (-1, 0, 0.5, 0.0), (9, 0, 0.5, 1.0), (0.7, 1.0, 0.4, 0.5)],
)
def test_scale(v: float, a: float, b: float, expected: float) -> None:
    assert scale(v, a, b) == pytest.approx(expected)


def indices_for(c) -> dict:
    return {i.id: i for i in compute_indices(c, compute_features(c))}


def test_revenge_index_hand() -> None:
    # F01 = 1.0 -> score 1.0. F03 = 1.0 -> score (1 - 0.2) / 0.5 clipped = 1.0.
    # F02: post-win entries with a baseline (>=3 prior entries) are wins at 3,5,...,15 = 7 < 8
    # -> insufficient, excluded. revenge_tendency = mean(1, 1) = 1.0, coverage 2/3.
    c = ctx(alternating(9, gap_after_loss=5, gap_after_win=60))
    idx = indices_for(c)["revenge_tendency"]
    assert idx.measured.value == pytest.approx(1.0)
    assert idx.components["coverage"].value == pytest.approx(2 / 3)
    assert any(n.startswith("F02:") for n in idx.notes)
    assert idx.measured.kind == "index"


def test_index_coverage_and_sim_only_inputs() -> None:
    c = synth("loss_holding")
    idx = indices_for(c)
    lh = idx["loss_holding"]
    # F08, F10.beyond_stop, F12 used; F19 hold rate needs the simulator -> 3/4
    assert lh.components["coverage"].value == pytest.approx(0.75)
    assert any("F19" in n for n in lh.notes)
    assert lh.measured.value > 0.7
    # patience: F15 journal variant is in minutes, anchors are for the sim share
    assert idx["patience"].measured.status == "not_computable"
    assert idx["chasing"].measured.status == "not_computable"


def test_risk_escalation_uses_negative_side_of_f05() -> None:
    esc = indices_for(synth("escalation"))["risk_escalation"]
    clean = indices_for(synth(None))["risk_escalation"]
    assert esc.measured.value > 0.7
    assert clean.measured.value < 0.2


def test_index_strength_is_weakest_input() -> None:
    c = ctx([Spec("loss", move=3.0)] * 15 + [Spec("win")] * 15)
    sdd = indices_for(c)["stop_discipline_deficit"]
    assert sdd.measured.evidence_strength == sdd.components["F10.beyond_stop"].evidence_strength


def test_no_inputs_is_not_computable() -> None:
    idx = indices_for(ctx([Spec("win")] * 3))
    assert idx["revenge_tendency"].measured.status == "not_computable"
    assert idx["revenge_tendency"].measured.value is None
