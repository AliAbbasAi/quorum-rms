"""Backtesting mode (D-031, SIM_SPEC_V2 §8) on real Binance 1-minute candles."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pytest

from quorum.engine.prop.ruleset import load_ruleset
from quorum.engine.prop.sim_eval import evaluate_sim
from quorum.market.timeframes import aggregate
from quorum.sim.engine import new_state
from quorum.sim.finalize import finalize
from quorum.sim.free import OrderIn, advance, place_order
from quorum.sim.scenario import backtest_spec, build_context, build_context_for
from tests.market_fixture import btc_1m, btc_bars

MIN = 60_000
START = int(datetime(2024, 3, 14, tzinfo=UTC).timestamp() * 1000)


def test_b14_aggregated_1m_matches_binance_15m() -> None:
    m15 = aggregate(btc_1m(), "15m")
    ref = btc_bars().between(int(m15.open_time[0]), int(m15.close_time[-1]) + 1)
    n = len(ref)
    assert n == len(m15) == 480
    for a in ("open_time", "open", "high", "low", "close"):
        assert np.allclose(getattr(m15, a)[:n], getattr(ref, a)), a
    assert np.allclose(m15.volume[:n], ref.volume, rtol=1e-6)


def test_b02_partial_hour_uses_only_minutes_so_far() -> None:
    b = btc_1m()
    i = int(np.searchsorted(b.open_time, START + 10 * 3_600_000 + 36 * MIN))  # the 10:36 minute
    h = aggregate(b.slice(0, i + 1), "1h")
    part = b.slice(i - 36, i + 1)  # 10:00 .. 10:36
    assert h.open_time[-1] == START + 10 * 3_600_000
    assert (h.open[-1], h.close[-1]) == (part.open[0], part.close[-1])
    assert h.high[-1] == part.high.max() and h.low[-1] == part.low.min()
    d = aggregate(b, "1d")
    assert list((d.open_time - d.open_time[0]) // 86_400_000) == [0, 1, 2, 3, 4]  # 00:00 UTC days


def test_spec_alignment_and_context_has_no_look_ahead() -> None:
    sp = backtest_spec(1, "BTCUSDT", start_ms=START + 7 * MIN, window_days=1)
    assert sp.replay_start_ms == START  # snapped to 15 minutes
    assert sp.start_ms == START - 3 * 86_400_000 and sp.warmup_bars == 3 * 1440
    assert sp.ctx_scale == 15 and sp.dp_every == 60 and sp.n_dps == 24
    bars = btc_1m().slice(0, sp.total_bars)
    ctx = build_context_for(sp, bars)
    # the context seen at a minute must not change when later minutes are removed
    i = sp.warmup_bars + 500
    cut = build_context_for(sp, bars.slice(0, i + 1))
    assert ctx.atr[i] == pytest.approx(cut.atr[i])
    assert np.isnan(ctx.setup_quality[i]) == np.isnan(cut.setup_quality[i])
    # minute 14 of a quarter hour still sees the previous 15m candle; minute 15 sees the new one
    full = build_context(aggregate(bars, "15m"))
    q = sp.warmup_bars // 15  # 15m index of the replay start
    assert ctx.atr[sp.warmup_bars + 13] == pytest.approx(full.atr[q - 1])
    assert ctx.atr[sp.warmup_bars + 14] == pytest.approx(full.atr[q])


def test_one_day_backtest_runs_minute_by_minute() -> None:
    sp = backtest_spec(1, "BTCUSDT", start_ms=START, window_days=1)
    bars = btc_1m().slice(0, sp.total_bars)
    ctx = build_context_for(sp, bars)
    rs = load_ruleset("ftmo_2step", account_size=10_000)
    st = new_state("bt000001", sp, 10_000, rs, mode="free")
    assert st.bar == sp.warmup_bars - 1 and bars.close_time[st.bar] + 1 == START
    px = float(bars.close[st.bar])
    st = place_order(st, bars, ctx, OrderIn(side="buy", notional=20_000, stop_price=px * 0.99), 0)
    while st.status == "active":
        st = advance(st, bars, ctx, rs, n=60)
    assert st.status == "finished"
    assert st.bar == sp.last_trade_bar
    assert len(st.marks) == 1440 // 15  # equity stored per 15 minutes
    assert len(st.obs) == 24  # one observation per replay hour
    s = finalize(st, bars, data_origin="synthetic")
    assert len([d for d in s.decisions if d.trigger == "scheduled"]) == 24
    r = evaluate_sim(s, rs, st.marks, 10_000, paths=200)
    assert r.status in ("incomplete", "failed", "passed")


def test_chunked_marks_reproduce_the_per_minute_breach() -> None:
    # 10x long on Breakout Turbo (3% max loss, breach at the floor): a 0.3% dip breaks it
    sp = backtest_spec(1, "BTCUSDT", start_ms=START, window_days=1)
    bars = btc_1m().slice(0, sp.total_bars)
    ctx = build_context_for(sp, bars)
    rs = load_ruleset("breakout_turbo", account_size=10_000)
    st = new_state("bt000002", sp, 10_000, rs, mode="free")
    st = place_order(st, bars, ctx, OrderIn(side="buy", notional=100_000), 0)
    while st.status == "active":
        st = advance(st, bars, ctx, rs, n=60)
    assert st.status == "breached" and st.live is not None and st.live.breach is not None
    live = st.live.breach
    s = finalize(st, bars, data_origin="synthetic")
    r = evaluate_sim(s, rs, st.marks, 10_000, paths=200)
    assert r.breach is not None and r.breach.rule == live.rule
    assert r.breach.value.value == pytest.approx(live.value_pct)  # same worst equity
    at = int(r.breach.at.timestamp() * 1000) if r.breach.at else 0
    assert at == int(bars.close_time[live.bar])  # same minute
