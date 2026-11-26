"""Simulator engine: hand-worked fills, fees, stops, gaps, targets, liquidation, live breach.

Hand-built bars: price 100, high 101, low 99 on every bar (true range 2, so ATR(14) = 2),
with chosen bars overridden. Account 10,000; fee 0.04% of notional per side.
"""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pytest

from quorum.engine.prop.ruleset import load_ruleset
from quorum.market.bars import Bars
from quorum.sim.engine import (
    DecisionIn,
    SimError,
    allowed_actions,
    decide,
    end_now,
    mark_shown,
    new_state,
)
from quorum.sim.finalize import finalize
from quorum.sim.scenario import ScenarioSpec, build_context
from tests.market_fixture import btc_bars

T0 = int(datetime(2024, 1, 3, tzinfo=UTC).timestamp() * 1000)  # a Wednesday
STEP = 900_000


def make_bars(
    n: int = 80, over: dict[int, tuple[float, float, float, float]] | None = None
) -> Bars:
    o = np.full(n, 100.0)
    h = np.full(n, 101.0)
    lo = np.full(n, 99.0)
    c = np.full(n, 100.0)
    for i, (a, b, x, y) in (over or {}).items():
        o[i], h[i], lo[i], c[i] = a, b, x, y
    ot = np.array([T0 + i * STEP for i in range(n)], dtype=np.int64)
    return Bars("BTCUSDT", "15m", ot, o, h, lo, c, np.ones(n), ot + STEP - 1)


def spec(**kw: int) -> ScenarioSpec:
    base = dict(
        scenario_id="t",
        symbol="BTCUSDT",
        start_ms=T0,
        warmup_bars=30,
        dp_every=4,
        n_dps=5,
        post_bars=12,
        seed=1,
    )
    base.update(kw)
    return ScenarioSpec(**base)  # type: ignore[arg-type]


def go(st, bars, ctx, rs=None, **d):  # type: ignore[no-untyped-def]
    return decide(st, bars, ctx, DecisionIn(**d), now_ms=T0, rs=rs)


def start(bars: Bars, profile: str | None = None, size: float = 10_000):  # type: ignore[no-untyped-def]
    rs = load_ruleset(profile, account_size=size) if profile else None
    return new_state("run00001", spec(), size, rs), build_context(bars), rs


# DP 0 is at bar 29 (warmup 30 - 1); orders fill at bar 30's open; next DP at bar 33.


def test_entry_fills_next_open_with_fee() -> None:
    bars = make_bars()
    st, ctx, _ = start(bars)
    assert allowed_actions(st) == ["ENTER_LONG", "ENTER_SHORT", "STAND_ASIDE"]
    st = go(st, bars, ctx, action="ENTER_LONG", size_pct_equity=100, stop_atr_mult=1.0)
    pos = st.position
    assert pos is not None
    assert pos.avg_entry == 100 and pos.qty == pytest.approx(100)  # 10,000 / 100
    assert st.balance == pytest.approx(10_000 - 4)  # 0.04% x 10,000
    assert pos.stop == pytest.approx(98)  # 100 - 1 x ATR(2)
    assert st.dp is not None and st.dp.bar == 33 and st.dp.trigger == "scheduled"
    assert allowed_actions(st) == ["HOLD", "ADD", "REDUCE", "EXIT", "MOVE_STOP"]


def test_stop_hit_inside_bar() -> None:
    bars = make_bars(over={31: (100, 101, 97.5, 99)})
    st, ctx, _ = start(bars)
    st = go(st, bars, ctx, action="ENTER_LONG", size_pct_equity=100, stop_atr_mult=1.0)
    t = st.trades[0]
    # exit at the stop 98: gross -200, fees 4 + 0.04% x 100 x 98 = 3.92 -> net -207.92
    assert (t.exit_price, t.exit_reason, t.outcome) == (98, "stop", "loss")
    assert t.realized_pnl == pytest.approx(-207.92)
    assert t.r_multiple == pytest.approx(-207.92 / 200)
    assert st.balance == pytest.approx(10_000 - 207.92)
    # a post-outcome decision point right after the stop
    assert st.dp is not None and (st.dp.trigger, st.dp.bar) == ("post_outcome", 31)


def test_gap_through_stop_fills_at_open() -> None:
    bars = make_bars(over={31: (96, 96.5, 95, 96)})
    st, ctx, _ = start(bars)
    st = go(st, bars, ctx, action="ENTER_LONG", size_pct_equity=100, stop_atr_mult=1.0)
    assert st.trades[0].exit_price == 96


def test_target_and_same_bar_conflict_takes_stop() -> None:
    bars = make_bars(over={31: (100, 104.5, 99.5, 104)})
    st, ctx, _ = start(bars)
    st = go(st, bars, ctx, action="ENTER_LONG", size_pct_equity=100, stop_atr_mult=1.0, target_r=2)
    assert (st.trades[0].exit_price, st.trades[0].exit_reason) == (104, "target")  # 100 + 2 x 2
    both = make_bars(over={31: (100, 105, 97, 101)})
    st, ctx, _ = start(both)
    st = go(st, both, ctx, action="ENTER_LONG", size_pct_equity=100, stop_atr_mult=1.0, target_r=2)
    assert st.trades[0].exit_reason == "stop"


def test_liquidation_without_stop() -> None:
    # 400% size: qty 400, fee 16 -> balance 9,984. Maintenance 0.5% x 400 x 100 = 200.
    # Liquidation price = 100 + (200 - 9,984) / 400 = 75.54
    bars = make_bars(over={31: (99, 99, 70, 72)})
    st, ctx, _ = start(bars)
    st = go(st, bars, ctx, action="ENTER_LONG", size_pct_equity=400)
    t = st.trades[0]
    assert t.exit_reason == "liquidation"
    assert t.exit_price == pytest.approx(75.54)


def test_short_side_and_leverage_cap() -> None:
    bars = make_bars(over={31: (100, 102.5, 99.5, 101)})
    st, ctx, _ = start(bars)
    st = go(st, bars, ctx, action="ENTER_SHORT", size_pct_equity=100, stop_atr_mult=1.0)
    assert st.trades[0].exit_price == 102 and st.trades[0].side == "short"
    st, ctx, _ = start(make_bars())
    b = make_bars()
    st = go(st, b, ctx, action="ENTER_LONG", size_pct_equity=400)
    st = go(st, b, ctx, action="ADD", size_pct_equity=400)  # 8x: allowed
    st = go(st, b, ctx, action="ADD", size_pct_equity=400)  # 12x: rejected
    assert st.decisions[-1].execution.result == "rejected"
    assert st.position is not None and st.position.adds == 1


def test_invalid_decisions_raise() -> None:
    bars = make_bars()
    st, ctx, _ = start(bars)
    with pytest.raises(SimError):
        go(st, bars, ctx, action="EXIT")
    with pytest.raises(SimError):
        go(st, bars, ctx, action="ENTER_LONG", size_pct_equity=100, target_r=2)  # target, no stop
    with pytest.raises(SimError):
        go(st, bars, ctx, action="ENTER_LONG")  # no size


def test_full_session_finishes_with_forced_close_and_finalizes() -> None:
    bars = make_bars()
    st, ctx, _ = start(bars)
    st = mark_shown(st, T0)
    st = decide(
        st,
        bars,
        ctx,
        DecisionIn(action="ENTER_LONG", size_pct_equity=50, reason_tag="trend", confidence_1to5=4),
        now_ms=T0 + 2500,
    )
    assert st.decisions[0].decision_latency_ms == 2500
    assert st.decisions[0].intent.reason_tag == "trend"
    while st.status == "active":
        st = go(st, bars, ctx, action="HOLD")
    assert st.status == "finished"
    t = st.trades[-1]
    assert t.is_forced_close and t.exit_reason == "forced_end"
    s = finalize(st, bars, data_origin="synthetic")
    assert s.mode == "simulation" and s.data_origin == "synthetic"
    assert {"non_trade_decisions", "market_context", "latency", "post_path"} <= s.capabilities
    assert len(s.decisions) == 5
    assert s.trades[0].post_exit_move_pct is not None


def test_end_now_and_determinism() -> None:
    bars = make_bars()
    st, ctx, _ = start(bars)
    a = go(st, bars, ctx, action="ENTER_LONG", size_pct_equity=100, stop_atr_mult=2.0)
    b = go(st, bars, ctx, action="ENTER_LONG", size_pct_equity=100, stop_atr_mult=2.0)
    assert a.model_dump() == b.model_dump()
    done = end_now(a, bars)
    assert done.status == "finished" and done.position is None and done.trades[-1].is_forced_close


def test_live_breach_ends_session_on_equity() -> None:
    # Breakout Turbo: 3% static max loss, breach AT the floor (le). 10,000 -> floor 9,700.
    # Long 100 units from 100 (balance 9,996 after fee); bar low 96.96 -> equity 9,692 < 9,700
    bars = make_bars(over={31: (100, 100, 96.96, 99)})
    st, ctx, rs = start(bars, profile="breakout_turbo")
    st = go(st, bars, ctx, rs=rs, action="ENTER_LONG", size_pct_equity=100)
    assert st.status == "breached"
    assert st.live is not None and st.live.breach is not None
    assert (st.live.breach.rule, st.live.breach.bar) == ("max_loss", 31)
    assert st.position is None and st.dp is None


def test_open_risk_breach_fundingpips_zero() -> None:
    # Zero: combined floating loss touching -1% of 10,000 = -100 breaches.
    # 100 units long from 100: low 99.0 -> floating -100 -> breach at bar 30 (fill bar)
    bars = make_bars(over={30: (100, 100.5, 99.0, 100)})
    st, ctx, rs = start(bars, profile="fundingpips_zero")
    st = go(st, bars, ctx, rs=rs, action="ENTER_LONG", size_pct_equity=100)
    assert st.live is not None and st.live.breach is not None
    assert st.live.breach.rule == "max_open_risk" and st.status == "breached"


def test_real_btc_window_runs_end_to_end() -> None:
    bars = btc_bars()
    sp = ScenarioSpec(
        scenario_id="BTC-fixture", symbol="BTCUSDT", start_ms=int(bars.open_time[0]), seed=3
    )
    ctx = build_context(bars)
    st = new_state("runreal01", sp, 10_000)
    rng = np.random.default_rng(3)
    while st.status == "active":
        acts = allowed_actions(st)
        a = str(rng.choice(acts))
        d: dict[str, object] = {"action": a}
        if a.startswith("ENTER") or a == "ADD":
            d["size_pct_equity"] = int(rng.choice([25, 50, 100]))
            d["stop_atr_mult"] = float(rng.choice([1.0, 2.0])) if a.startswith("ENTER") else None
        if a == "REDUCE":
            d["reduce_fraction"] = 50
        if a == "MOVE_STOP":
            d["stop_atr_mult"] = 2.0
        st = decide(st, bars, ctx, DecisionIn(**d), now_ms=T0)  # type: ignore[arg-type]
    s = finalize(st, bars, data_origin="synthetic")
    assert st.status == "finished" and len(s.decisions) >= sp.n_dps
    assert all(t.closed_at >= t.opened_at for t in s.trades)
    # balance reconciles with trade PnL
    assert st.balance == pytest.approx(10_000 + sum(t.realized_pnl or 0 for t in s.trades))
