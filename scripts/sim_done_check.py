"""P4 done-check: a full replay session on a real historical window, played by a script.

Fetches real Binance USD-M futures candles (cached to data/market/), plays every decision
point with a seeded rule-based policy that only looks at visible candles, finalizes the run
to a CanonicalSession and builds the report. Behavior is scripted, so the session is
data_origin="synthetic" (CLAUDE.md research integrity); only the prices are real.

    uv run python ../scripts/sim_done_check.py --seed 11 [--mode free] [--profile ID] [--out FILE]
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from quorum import rules
from quorum.engine.prop.ruleset import load_ruleset
from quorum.engine.prop.sim_eval import evaluate_sim
from quorum.market.cache import load_bars
from quorum.report.build import build_report
from quorum.sim.engine import DecisionIn, SimError, allowed_actions, decide, new_state
from quorum.sim.finalize import finalize
from quorum.sim.free import OrderIn, advance, close_position, place_order
from quorum.sim.scenario import backtest_spec, build_context_for, pick_scenario

SIM_IDS = ("F13", "F14", "F15", "F16", "F17", "F19", "F20", "F21", "F22")


def policy(
    rng: np.random.Generator, close: np.ndarray, flat: bool, entry: float | None, side: str | None
) -> dict[str, Any]:
    """Visible candles only: momentum entries (sometimes late), cut some losers, hold others."""
    move = (close[-1] - close[-9]) / close[-9] * 100  # % over the last 8 candles
    if flat:
        if abs(move) > 0.4 or rng.random() < 0.35:
            act = "ENTER_LONG" if (move > 0) ^ (rng.random() < 0.25) else "ENTER_SHORT"
            return {
                "action": act,
                "size_pct_equity": int(rng.choice([25, 50, 100])),
                "stop_atr_mult": float(rng.choice([1.0, 2.0, 3.0])),
                "target_r": int(rng.choice([1, 2, 3])) if rng.random() < 0.6 else None,
                "reason_tag": "breakout" if abs(move) > 0.4 else "trend",
                "confidence_1to5": int(rng.integers(1, 6)),
            }
        return {"action": "STAND_ASIDE", "reason_tag": "no setup"}
    assert entry is not None and side is not None
    pnl = (close[-1] - entry) / entry * (1 if side == "long" else -1) * 100
    r = rng.random()
    if pnl < -0.5 and r < 0.4:
        return {"action": "EXIT"}
    if pnl < -0.3 and r < 0.15:
        return {"action": "ADD", "size_pct_equity": 25}
    if pnl > 0.6 and r < 0.3:
        return {"action": "EXIT"}
    if pnl > 0.6 and r < 0.5:
        return {"action": "REDUCE", "reduce_fraction": 50}
    return {"action": "HOLD"}


def play_free_step(st, bars, ctx, rs, rng, clock):  # type: ignore[no-untyped-def]
    """Free play: look every 4 candles, act with the same policy, then let 4 candles run."""
    pos = st.position
    price = float(bars.close[st.bar])
    d = policy(
        rng,
        bars.close[: st.bar + 1],
        pos is None,
        pos.avg_entry if pos else None,
        pos.side if pos else None,
    )
    eq = st.balance + (
        0.0
        if pos is None
        else (price - pos.avg_entry) * pos.qty * (1 if pos.side == "long" else -1)
    )
    act = d["action"]
    if act in ("ENTER_LONG", "ENTER_SHORT") and pos is None:
        s = 1 if act == "ENTER_LONG" else -1
        stop = price * (1 - s * d["stop_atr_mult"] / 200)  # 0.5 / 1 / 1.5 % away
        o: dict[str, Any] = {
            "side": "buy" if s > 0 else "sell",
            "notional": eq * d["size_pct_equity"] / 100,
            "stop_price": stop,
            "reason_tag": d.get("reason_tag"),
        }
        if d.get("target_r"):
            o["target_price"] = price + d["target_r"] * (price - stop)
        st = place_order(st, bars, ctx, OrderIn(**o), now_ms=clock)
    elif act in ("EXIT", "REDUCE") and pos is not None:
        st = close_position(st, bars, ctx, 100 if act == "EXIT" else 50, now_ms=clock)
    elif act == "ADD" and pos is not None:
        side = "buy" if pos.side == "long" else "sell"
        with contextlib.suppress(SimError):  # not enough margin: skip the add
            st = place_order(st, bars, ctx, OrderIn(side=side, notional=eq * 0.25), now_ms=clock)
    return advance(st, bars, ctx, rs, n=st.spec.dp_every)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--profile", default=None, help="play under live prop limits")
    ap.add_argument("--account", type=float, default=10_000)
    ap.add_argument("--out", type=Path, default=None, help="write the report JSON here")
    ap.add_argument("--mode", choices=["guided", "free"], default="guided")
    ap.add_argument("--days", type=int, default=5, help="free mode: replay window in days")
    a = ap.parse_args()

    spec = (
        backtest_spec(a.seed, a.symbol, window_days=a.days)  # 1m replay (D-031)
        if a.mode == "free"
        else pick_scenario(a.seed, a.symbol, rules.SIM_N_DPS)
    )
    bars = load_bars(spec.symbol, spec.interval, spec.start_ms, spec.end_ms, market="futures")
    if len(bars) < spec.total_bars:
        sys.exit(f"incomplete market data: {len(bars)} of {spec.total_bars} bars")
    bars = bars.slice(0, spec.total_bars)
    ctx = build_context_for(spec, bars)
    rs = load_ruleset(a.profile, account_size=a.account) if a.profile else None
    st = new_state(f"donecheck{a.seed:04d}", spec, a.account, rs, mode=a.mode)
    rng = np.random.default_rng(a.seed)
    clock = spec.start_ms
    while a.mode == "free" and st.status == "active":
        st = play_free_step(st, bars, ctx, rs, rng, clock)
    while a.mode == "guided" and st.status == "active":
        pos = st.position
        d = policy(
            rng,
            bars.close[: st.bar + 1],
            pos is None,
            pos.avg_entry if pos else None,
            pos.side if pos else None,
        )
        if d["action"] not in allowed_actions(st):
            d = {"action": "HOLD"}
        d = {k: v for k, v in d.items() if v is not None}
        if st.dp is not None and st.dp.shown_at_ms is None:
            st.dp.shown_at_ms = clock
        clock += int(rng.integers(2_000, 40_000))  # scripted "thinking time"
        st = decide(st, bars, ctx, DecisionIn(**d), now_ms=clock, rs=rs)

    session = finalize(st, bars, data_origin="synthetic")
    report = build_report(session)
    feats = {f.id: f for f in report.behavioral}
    print(f"scenario {spec.scenario_id}: {len(bars)} real candles, status {st.status}")
    print(
        f"decisions {len(session.decisions)}, trades {len(session.trades)}, "
        f"balance {st.balance:,.2f} from {a.account:,.0f}, data_origin {session.data_origin}"
    )
    for fid in SIM_IDS:
        m = feats[fid].measured
        val = f"{m.value:.3f} {m.unit}" if m.value is not None else (m.reason or "")
        print(f"  {fid:4} {m.status:18} n={m.n_obs!s:4} {val}")
    if rs is not None:
        pr = evaluate_sim(session, rs, st.marks, a.account, paths=2000)
        b = pr.breach
        print(f"prop {rs.id}: {pr.status}" + (f", {b.rule} at {b.at}" if b else ""))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(report.model_dump(mode="json"), indent=1), encoding="utf-8")
        print(f"report -> {a.out}")


if __name__ == "__main__":
    main()
