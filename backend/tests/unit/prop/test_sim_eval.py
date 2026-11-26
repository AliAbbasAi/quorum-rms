"""Prop check for simulator sessions: live equity breach replayed from the bar marks."""

from __future__ import annotations

import pytest

from quorum.engine.prop.ruleset import load_ruleset
from quorum.engine.prop.sim_eval import SIM_NOTE, evaluate_sim
from quorum.sim.engine import DecisionIn, decide, new_state
from quorum.sim.finalize import finalize
from quorum.sim.scenario import build_context
from tests.unit.sim.test_engine import T0, make_bars, spec


def _run(over: dict[int, tuple[float, float, float, float]], size: int = 100):  # type: ignore[no-untyped-def]
    bars = make_bars(over=over)
    st = new_state("run00001", spec(), 10_000, None)  # played without a profile
    ctx = build_context(bars)
    st = decide(st, bars, ctx, DecisionIn(action="ENTER_LONG", size_pct_equity=size), now_ms=T0)
    while st.status == "active":
        st = decide(st, bars, ctx, DecisionIn(action="HOLD"), now_ms=T0)
    return st, finalize(st, bars, data_origin="synthetic")


def test_intrabar_dip_breaches_turbo_even_though_trade_closed_flat() -> None:
    # low 96.96 on bar 31: equity 9,692 < 9,700 floor (3% of 10,000), then price recovers
    st, s = _run({31: (100, 100, 96.96, 99)})
    rs = load_ruleset("breakout_turbo", account_size=5_000)  # scaled: same % on a 5k account
    r = evaluate_sim(s, rs, st.marks, 10_000, paths=200)
    assert r.status == "failed" and r.breach is not None
    assert r.breach.rule == "max_loss"
    assert r.breach.value.value == pytest.approx(100 * (10_000 - 9_692) / 10_000)
    assert r.breach.trade_id == s.trades[0].trade_id
    assert SIM_NOTE in r.notes
    assert "max_open_risk" not in r.not_evaluable


def test_no_breach_keeps_closed_trade_result() -> None:
    st, s = _run({}, size=25)
    r = evaluate_sim(
        s, load_ruleset("ftmo_2step", account_size=100_000), st.marks, 10_000, paths=200
    )
    assert r.breach is None and r.status in ("incomplete", "passed")


def test_open_risk_rule_only_in_sim() -> None:
    st, s = _run({30: (100, 100.5, 99.0, 100)})
    r = evaluate_sim(
        s, load_ruleset("fundingpips_zero", account_size=10_000), st.marks, 10_000, paths=200
    )
    assert r.breach is not None and r.breach.rule == "max_open_risk"
