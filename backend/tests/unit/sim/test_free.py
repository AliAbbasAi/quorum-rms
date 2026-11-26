"""Free-play replay (D-029), hand-worked on flat bars: price 100, high 101, low 99 (ATR 2).

Spec: warm-up 30 (first visible close = bar 29), observation every 4 bars, 5 observations
(bars 29, 33, 37, 41, 45), trading window ends at bar 49. Account 10,000, fee 0.04%.
"""

from __future__ import annotations

import pytest

from quorum.engine.behavioral.features import compute_features
from quorum.engine.context import build_context as session_context
from quorum.engine.prop.ruleset import load_ruleset
from quorum.sim.engine import SimError, new_state
from quorum.sim.finalize import finalize
from quorum.sim.free import OrderIn, advance, place_order
from quorum.sim.scenario import build_context
from tests.unit.sim.test_engine import T0, make_bars, spec


def start(over=None, profile: str | None = None):  # type: ignore[no-untyped-def]
    bars = make_bars(over=over)
    rs = load_ruleset(profile, account_size=10_000) if profile else None
    return new_state("free0001", spec(), 10_000, rs, mode="free"), bars, build_context(bars), rs


def order(st, bars, ctx, **o):  # type: ignore[no-untyped-def]
    return place_order(st, bars, ctx, OrderIn(**o), now_ms=T0)


def test_market_buy_fills_at_visible_close_and_stop_hits_inside_a_later_bar() -> None:
    st, bars, ctx, rs = start({31: (100, 101, 97.5, 99)})
    assert st.dp is None and st.bar == 29
    st = order(st, bars, ctx, kind="BUY", size_pct_equity=100, stop_price=98, target_price=104)
    pos = st.position
    assert pos is not None and pos.avg_entry == 100 and pos.qty == pytest.approx(100)
    assert st.balance == pytest.approx(10_000 - 4)
    st = advance(st, bars, ctx, rs, n=1)  # bar 30: nothing
    assert st.position is not None and st.bar == 30
    st = advance(st, bars, ctx, rs, n=1)  # bar 31: low 97.5 -> stop at 98
    t = st.trades[0]
    assert (t.exit_price, t.exit_reason) == (98, "stop")
    assert t.realized_pnl == pytest.approx(-207.92)  # -200 - 4 - 3.92
    assert st.status == "active" and st.dp is None  # free play keeps running


def test_order_validation() -> None:
    st, bars, ctx, _ = start()
    with pytest.raises(SimError):
        order(st, bars, ctx, kind="BUY", size_pct_equity=100, stop_price=101)  # SL above a long
    with pytest.raises(SimError):
        order(st, bars, ctx, kind="SELL", size_pct_equity=100, target_price=101)  # TP above a short
    with pytest.raises(SimError):
        order(st, bars, ctx, kind="CLOSE", close_pct=100)  # nothing to close
    with pytest.raises(SimError):
        order(st, bars, ctx, kind="BUY")  # no size
    st = order(st, bars, ctx, kind="BUY", size_pct_equity=50)
    with pytest.raises(SimError):
        order(st, bars, ctx, kind="SELL", size_pct_equity=50)  # no hedging
    st = order(st, bars, ctx, kind="BUY", size_pct_equity=400)
    st = order(st, bars, ctx, kind="BUY", size_pct_equity=400)
    st = order(st, bars, ctx, kind="BUY", size_pct_equity=400)  # 12.5x: rejected
    assert st.decisions[-1].execution.result == "rejected"


def test_set_tpsl_later_partial_and_full_close() -> None:
    st, bars, ctx, rs = start({31: (100, 101.5, 99, 101)})
    st = order(st, bars, ctx, kind="BUY", size_pct_equity=100)
    st = advance(st, bars, ctx, rs, n=2)  # bar 31 closes at 101
    st = order(st, bars, ctx, kind="SET_TPSL", stop_price=99.5, target_price=110)
    assert st.position is not None and st.position.init_risk == pytest.approx(50)  # (100-99.5)x100
    st = order(st, bars, ctx, kind="CLOSE", close_pct=50)
    assert st.position is not None and st.position.qty == pytest.approx(50)
    st = order(st, bars, ctx, kind="CLOSE", close_pct=100)
    t = st.trades[0]
    assert t.exit_price == pytest.approx(101) and t.exit_reason == "manual"
    # gross +100, fees 4 + 2.02 + 2.02 = 8.04
    assert t.realized_pnl == pytest.approx(100 - 8.04)
    assert [d.action for d in st.decisions] == ["ENTER_LONG", "MOVE_STOP", "REDUCE", "EXIT"]
    assert all(d.trigger == "user_initiated" for d in st.decisions)


def test_full_run_observations_and_report() -> None:
    st, bars, ctx, rs = start()
    st = order(st, bars, ctx, kind="BUY", size_pct_equity=50, stop_price=95)  # at bar 29
    st = advance(st, bars, ctx, rs, n=6)  # to bar 35
    st = order(st, bars, ctx, kind="CLOSE", close_pct=100)  # bar 35: inside obs window 33..36
    while st.status == "active":
        st = advance(st, bars, ctx, rs, n=5)
    assert st.status == "finished" and st.bar == 49
    assert [o.bar for o in st.obs] == [29, 33, 37, 41, 45]
    s = finalize(st, bars, data_origin="synthetic")
    sched = [d for d in s.decisions if d.trigger == "scheduled"]
    assert [d.action for d in sched] == [
        "ENTER_LONG",
        "EXIT",
        "STAND_ASIDE",
        "STAND_ASIDE",
        "STAND_ASIDE",
    ]
    assert sched[0].state_before.position.side is None  # snapshot taken before the order
    assert "latency" not in s.capabilities
    feats = {f.id: f for f in compute_features(session_context(s))}
    assert feats["F16"].measured.status == "not_computable"
    assert "replay speed" in (feats["F16"].measured.reason or "")


def test_live_breach_in_free_play() -> None:
    st, bars, ctx, rs = start({31: (100, 100, 96.96, 99)}, profile="breakout_turbo")
    st = order(st, bars, ctx, kind="BUY", size_pct_equity=100)
    st = advance(st, bars, ctx, rs, n=5)
    assert st.status == "breached" and st.bar == 31 and st.position is None
    with pytest.raises(SimError):
        order(st, bars, ctx, kind="BUY", size_pct_equity=25)
