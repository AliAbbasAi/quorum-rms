"""Evaluator, attribution and Monte Carlo on hand-built sessions."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from quorum.engine.prop.evaluator import evaluate
from quorum.engine.prop.ruleset import load_ruleset
from quorum.ingestion.ingest import ingest_bytes
from quorum.schemas.prop import PropResult, RuleSet
from quorum.synthetic import SynthConfig, generate_session
from tests.builders import T0, Spec, session
from tests.unit.ingestion.test_sequence_mode import MAPPING, _csv
from tests.unit.schemas.test_measured_only import WHITELIST, numeric_violations


def static10(**kw: Any) -> RuleSet:
    return RuleSet(
        id="t",
        display_name="t",
        version=1,
        account_size=10_000,
        phases=[{"name": "p1", "profit_target_pct": 50}],
        limits={"max_loss_pct": 10, **kw},
    )


def revenge_breach_session():
    # Builder: entry 100, move 1 point. notional 50,000 -> qty 500 -> -500; 100,000 -> -1,000.
    # t0 loss -500 (9,500); t1 opened 5 min later, double size, loss -1,000 -> 8,500 < 9,000.
    return session(
        [
            Spec("loss", notional=50_000.0),
            Spec("loss", notional=100_000.0, gap=5),
        ],
        balance=10_000.0,
    )


def test_breach_and_attribution_hand() -> None:
    r = evaluate(revenge_breach_session(), static10(), sizing="raw_dollars", paths=200)
    assert r.status == "failed"
    b = r.breach
    assert b is not None
    assert (b.rule, b.trade_id, b.limit) == ("max_loss", "t001", 10.0)
    assert b.value.value == pytest.approx(15.0)  # 1,500 below 10,000
    assert b.at is not None
    a = r.attribution
    assert a is not None
    # window losses 500 + 1,000; flagged t001 (F01 fast re-entry, F04 escalation) = 1,000
    assert a.flagged_share_of_loss.value == pytest.approx(1000 / 1500)
    t1 = next(x for x in a.trades if x.trade_id == "t001")
    assert t1.flags == [
        "F01 fast re-entry after a loss",
        "F04 size escalation within a losing streak",
    ]
    assert t1.pnl.value == pytest.approx(-1000.0)
    assert "67% of the loss came from 1 trade(s)" in a.finding
    assert r.pass_probability is None  # fewer than 10 trades


def test_sizing_auto_and_return_scaling() -> None:
    s = revenge_breach_session()
    scaled = evaluate(s, static10(), paths=50)
    assert scaled.sizing == "return_scaled"
    # -5% then -1,000 / 9,500 = -10.526%: 10,000 -> 9,500 -> 8,500 on a 10k account as well
    assert scaled.breach is not None and scaled.breach.value.value == pytest.approx(15.0)
    on_20k = evaluate(s, static10().model_copy(update={"account_size": 20_000}), paths=50)
    assert on_20k.breach is not None and on_20k.breach.value.value == pytest.approx(15.0)
    no_balance = session([Spec("loss", notional=50_000.0), Spec("loss", notional=100_000.0)])
    raw = evaluate(no_balance, static10(), paths=50)
    assert raw.sizing == "raw_dollars"
    assert any("not scaled" in n for n in raw.notes)


def test_passing_two_step_reports_phases() -> None:
    # +100 each, one trade per day so the day-block bootstrap has 14 days to draw from
    specs = [
        Spec("win", notional=10_000.0, move=1.0, at=T0 + timedelta(days=d, hours=10))
        for d in range(14)
    ]
    r = evaluate(
        session(specs, balance=10_000.0),
        load_ruleset("two_step_standard"),
        sizing="raw_dollars",
        paths=100,
    )
    assert r.status == "passed"
    assert [p.status for p in r.phases] == ["passed", "passed"]
    assert r.phases[0].n_trades == 8 and r.phases[1].n_trades == 5
    assert r.phases[0].profit_pct is not None
    assert r.phases[0].profit_pct.value == pytest.approx(8.0)
    assert r.breach is None and r.attribution is None
    assert r.pass_probability is not None
    assert r.pass_probability.p_pass.value == 1.0  # every resampled trade is a +1% win


def test_sequence_only_history_marks_rules_not_evaluable() -> None:
    res = ingest_bytes(_csv(40), mapping=MAPPING, starting_balance=5_000)
    r = evaluate(res.session, load_ruleset("instant_funding_strict"), paths=100)
    assert set(r.not_evaluable) == {"daily_loss", "consistency"}
    assert r.phases[0].n_trading_days is None
    pp = r.pass_probability
    assert pp is not None
    assert pp.p_pass.status == "not_computable"  # no target
    assert "single trades" in pp.method
    r2 = evaluate(res.session, load_ruleset("one_step_trailing"), paths=100)
    assert any("approximated" in n for n in r2.notes)


def test_monte_carlo_is_seeded_and_uses_day_blocks() -> None:
    s = generate_session(
        SynthConfig(n_trades=120, seed=8, patterns=frozenset({"revenge"}), base_notional=20_000)
    )
    rs = load_ruleset("two_step_standard")
    a = evaluate(s, rs, paths=300, seed=1).pass_probability
    b = evaluate(s, rs, paths=300, seed=1).pass_probability
    c = evaluate(s, rs, paths=300, seed=2).pass_probability
    assert a is not None and b is not None and c is not None
    assert a.model_dump() == b.model_dump()
    assert a.model_dump() != c.model_dump()
    assert "block bootstrap" in a.method
    assert a.p_pass.kind == "model_prediction"
    total = (
        (a.p_pass.value or 0)
        + (a.p_incomplete.value or 0)
        + sum(m.value or 0 for m in a.p_fail_by_rule.values())
    )
    assert total == pytest.approx(1.0)


def test_synthetic_flag_and_measured_only() -> None:
    s = generate_session(SynthConfig(n_trades=60, seed=8))
    r = evaluate(s, load_ruleset("two_step_standard"), paths=50)
    assert r.data_origin == "synthetic" and r.notes[0].startswith("synthetic data")
    allowed = WHITELIST | {
        "PropResult.ruleset_version",
        "PropResult.account_size",
        "Breach.limit",
        "PhaseProgress.target_pct",
        "PhaseProgress.n_trading_days",
        "PhaseProgress.n_trades",
        "ConditionStatus.limit",
        "TimelinePoint.event",
        "TimelinePoint.balance",
        "TimelinePoint.daily_floor",
        "TimelinePoint.max_loss_floor",
    }
    assert [v for v in numeric_violations(PropResult) if v not in allowed] == []
