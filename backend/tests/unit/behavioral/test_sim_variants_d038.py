"""D-038: simulator variants of F10 (stop discipline) and F06 (activity), real candle fixture."""

from __future__ import annotations

import pytest

from quorum import rules
from quorum.engine.behavioral.sim_features import _loosened
from quorum.report.build import build_report
from quorum.schemas.canonical import CanonicalSession
from quorum.sim.engine import DecisionIn, decide, new_state
from quorum.sim.finalize import finalize
from quorum.sim.scenario import ScenarioSpec, build_context_for
from tests.market_fixture import btc_bars

BARS = btc_bars()


def scripted_session() -> CanonicalSession:
    """Enter every time flat, alternating no stop / 1 ATR stop; when holding a stop, loosen it to
    3 ATR once, then exit at the next decision point."""
    spec = ScenarioSpec(
        scenario_id="d038", symbol="BTCUSDT", start_ms=int(BARS.open_time[0]), seed=1
    )
    bars = BARS.between(spec.start_ms, spec.end_ms)
    ctx = build_context_for(spec, bars)
    st = new_state("d038", spec, 10_000.0)
    k = 0
    moved = False
    clock = spec.start_ms
    while st.status == "active":
        pos = st.position
        if pos is None:
            stop = 1.0 if k % 2 else None
            d = DecisionIn(action="ENTER_LONG", size_pct_equity=50, stop_atr_mult=stop)
            k += 1
            moved = False
        elif pos.stop is not None and not moved:
            d = DecisionIn(action="MOVE_STOP", stop_atr_mult=3.0)
            moved = True
        else:
            d = DecisionIn(action="EXIT")
        clock += 5_000
        if st.dp is not None and st.dp.shown_at_ms is None:
            st.dp.shown_at_ms = clock - 1_000
        st = decide(st, bars, ctx, d, now_ms=clock)
    return finalize(st, bars, data_origin="synthetic")


@pytest.fixture(scope="module")
def session() -> CanonicalSession:
    return scripted_session()


def test_f10_sim_by_hand(session: CanonicalSession) -> None:
    feats = {f.id: f for f in build_report(session).behavioral}
    f10 = feats["F10"]
    entries = [
        d for d in session.decisions if d.action == "ENTER_LONG" and d.execution.result == "filled"
    ]
    bare = sum(d.intent.planned_stop is None for d in entries)
    assert f10.measured.value == pytest.approx(bare / len(entries))
    assert 0.3 < f10.measured.value < 0.7  # alternating
    loosened = [d for d in session.decisions if _loosened(d)]
    assert loosened, "a 1 ATR stop moved to 3 ATR below price is further from entry"
    assert all(d.state_before.position.stop is not None for d in loosened)
    widen = f10.components["widen_per_10"]
    assert widen.value == pytest.approx(10 * len(loosened) / len(entries))


def test_loosen_direction() -> None:
    s = scripted_session()
    move = next(d for d in s.decisions if d.action == "MOVE_STOP")
    pos = move.state_before.position
    assert pos.stop is not None
    tighter = move.model_copy(
        update={"intent": move.intent.model_copy(update={"planned_stop": pos.stop + 1})}
    )
    assert not _loosened(tighter)
    short = move.model_copy(
        update={
            "state_before": move.state_before.model_copy(
                update={"position": pos.model_copy(update={"side": "short"})}
            )
        }
    )
    assert _loosened(short) is (
        move.intent.planned_stop is not None and move.intent.planned_stop > pos.stop
    )


def test_f06_sim_by_hand(session: CanonicalSession) -> None:
    feats = {f.id: f for f in build_report(session).behavioral}
    f06 = feats["F06"]
    flat = [
        d
        for d in session.decisions
        if d.state_before.position.side is None
        and d.context.setup_quality is not None
        and d.trigger != "user_initiated"
    ]
    enter = [d.action.startswith("ENTER") for d in flat]
    valid = [(d.context.setup_quality or 0) >= rules.SIM_VALID_SETUP for d in flat]
    gap = f06.components["action_rate_gap"]
    if len(flat) >= 2 * rules.SIM_F06_MIN:
        assert gap.value == pytest.approx(sum(enter) / len(flat) - sum(valid) / len(flat))
    else:
        assert gap.status == "insufficient_data"
    assert all(enter)  # the script enters every time it is flat


def test_journal_f10_gains_no_stop_and_index_inputs() -> None:
    idx = rules.INDEX_INPUTS["stop_discipline_deficit"]
    assert set(idx) == {"F10.beyond_stop", "F10.no_stop", "F10.widen_per_10"}
    assert "F06.action_rate_gap" in rules.INDEX_INPUTS["overtrading"]
    assert rules.RULES_VERSION == "rules-2026.11.2"
