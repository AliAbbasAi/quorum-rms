"""Persona audit on the real candle fixture (2 windows x 2 seeds): play, pool, checks, report."""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime

import numpy as np
import pytest

from quorum.ensemble.audit import (
    BENCHMARK,
    _js,
    direction_checks,
    play,
    pool,
    run_audit,
    to_decision,
)
from quorum.ensemble.audit_report import to_markdown
from quorum.ensemble.policy import compute_policy
from quorum.ensemble.schemas import ALL_PERSONAS, STATES, load_persona
from quorum.sim.engine import new_state
from quorum.sim.scenario import ScenarioSpec, build_context_for
from tests.market_fixture import btc_bars
from tests.unit.ensemble.test_policy import UP_GOOD

BARS = btc_bars()


def windows() -> list[tuple[ScenarioSpec, object]]:
    out = []
    for k, off in enumerate((0, 192)):
        sp = ScenarioSpec(
            scenario_id=f"fx{k}", symbol="BTCUSDT", start_ms=int(BARS.open_time[off]), seed=k
        )
        out.append((sp, BARS.between(sp.start_ms, sp.end_ms)))
    return out


@pytest.fixture(scope="module")
def result():  # type: ignore[no-untyped-def]
    return run_audit(windows(), [1, 2])  # type: ignore[arg-type]


def test_play_is_seeded_and_uses_the_simulator() -> None:
    sp, bars = windows()[0]
    ctx = build_context_for(sp, bars)  # type: ignore[arg-type]
    spec = load_persona("revenge_trader")
    a = play(spec, sp, bars, ctx, 1)  # type: ignore[arg-type]
    b = play(spec, sp, bars, ctx, 1)  # type: ignore[arg-type]
    assert [r.action for r in a.records] == [r.action for r in b.records]
    assert len(a.records) == len(a.session.decisions) >= sp.n_dps
    assert a.session.data_origin == "synthetic"
    c = play(spec, sp, bars, ctx, 2)  # type: ignore[arg-type]
    assert [r.action for r in c.records] != [r.action for r in a.records]


def test_decision_mapping() -> None:
    sp, _ = windows()[0]
    st = new_state("x", sp, 10_000.0)
    stable = load_persona("stable_professional")
    pol = compute_policy(stable, STATES["flat"], UP_GOOD)
    d, mult, stop = to_decision("ENTER_LONG", stable, pol, st, np.random.default_rng(0))
    assert (d.size_pct_equity, d.stop_atr_mult, d.target_r, stop, mult) == (50, 2.0, 2, True, 1.0)
    revenge = load_persona("revenge_trader")
    pol = compute_policy(revenge, STATES["flat_after_losses"], UP_GOOD)  # size x[2.0, 3.0]
    d, mult, _ = to_decision("ENTER_LONG", revenge, pol, st, np.random.default_rng(0))
    assert mult is not None and 2.0 <= mult <= 3.0 and d.size_pct_equity in (100, 200)
    d, _, _ = to_decision("MOVE_STOP_AWAY", revenge, pol, st, np.random.default_rng(0))
    assert d.action == "HOLD"  # no position, no stop to move


def test_pool_keeps_every_trade_and_spaces_runs(result) -> None:  # type: ignore[no-untyped-def]
    sp, bars = windows()[0]
    ctx = build_context_for(sp, bars)  # type: ignore[arg-type]
    spec = load_persona("hyper_scalper")
    runs = [play(spec, sp, bars, ctx, s) for s in (1, 2)]  # type: ignore[arg-type]
    pooled = pool(runs, "p")
    assert len(pooled.trades) == sum(len(r.session.trades) for r in runs)
    assert len({t.trade_id for t in pooled.trades}) == len(pooled.trades)
    first = [t for t in pooled.trades if t.trade_id.startswith("r0000-")]
    second = [t for t in pooled.trades if t.trade_id.startswith("r0001-")]
    assert max(t.closed_at for t in first) < min(t.opened_at for t in second)
    ids = {d.event_id for d in pooled.decisions}
    assert all(t.entry_decision_id in ids for t in pooled.trades if t.entry_decision_id)


def test_js_by_hand() -> None:
    assert _js(Counter(a=1), Counter(a=5)) == pytest.approx(0.0)
    assert _js(Counter(a=1), Counter(b=1)) == pytest.approx(np.log(2))
    assert _js(Counter(), Counter(a=1)) is None


def test_direction_rules() -> None:
    vals = {p: {"revenge_tendency": 0.2} for p in ALL_PERSONAS}
    vals["revenge_trader"]["revenge_tendency"] = 0.5
    vals[BENCHMARK]["revenge_tendency"] = 0.1
    checks = {(c.persona, c.metric): c.result for c in direction_checks(vals)}  # type: ignore[arg-type]
    assert checks[("revenge_trader", "revenge_tendency")] == "pass"
    assert checks[("revenge_trader", "risk_escalation")] == "not testable"
    assert checks[(BENCHMARK, "revenge_tendency")] == "pass"  # lowest of all
    vals[BENCHMARK]["revenge_tendency"] = 0.6
    checks = {(c.persona, c.metric): c.result for c in direction_checks(vals)}  # type: ignore[arg-type]
    assert checks[("revenge_trader", "revenge_tendency")] == "fail"
    assert checks[(BENCHMARK, "revenge_tendency")] == "fail"


def test_audit_runs_end_to_end_and_reports(result) -> None:  # type: ignore[no-untyped-def]
    assert set(result.values) == set(ALL_PERSONAS)
    assert len(result.js) == 28 and 0.0 <= result.accuracy <= 1.0
    assert sum(sum(c.values()) for c in result.confusion.values()) == 8 * 2 * 2
    assert result.n_trades["hyper_scalper"] > result.n_trades[BENCHMARK]  # overtrading shows
    text = to_markdown(result, datetime(2026, 11, 27, tzinfo=UTC), "rules-test")
    assert "data_origin = synthetic" in text and "## Direction checks" in text
    assert text.count("| fx") == 2
