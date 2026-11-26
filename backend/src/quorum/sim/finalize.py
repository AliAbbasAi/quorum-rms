"""Finished simulator run -> CanonicalSession (the same interchange as an uploaded history).

Post-path values are filled from bars after the decision, which the trader never saw:
- trade.post_exit_move_pct: best move in the trade's direction within SIM_RECOVERY_BARS after exit
- decision.context.recovery_atr: best move for the held position within SIM_RECOVERY_BARS after a
  decision point taken under an adverse move (F20 panic exits)
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Literal

import numpy as np

from quorum import rules
from quorum.ingestion.canonicalize import compute_capabilities
from quorum.market.bars import Bars
from quorum.schemas.canonical import AccountInfo, CanonicalSession, SourceInfo
from quorum.sim.engine import SimState


def _best_move(bars: Bars, from_bar: int, side: str, ref: float, scale: int = 1) -> float | None:
    j = min(len(bars), from_bar + 1 + rules.SIM_RECOVERY_BARS * scale)
    if from_bar + 1 >= j:
        return None
    if side == "long":
        return float(np.max(bars.high[from_bar + 1 : j]) - ref)
    return float(ref - np.min(bars.low[from_bar + 1 : j]))


def finalize(
    st: SimState, bars: Bars, data_origin: Literal["real", "synthetic"] = "real"
) -> CanonicalSession:
    if st.status == "active":
        raise ValueError("session is still running")
    by_id = {t.trade_id: t for t in st.trades}
    trades = []
    for ex in st.exits:
        t = by_id[ex.trade_id]
        move = _best_move(bars, ex.bar, ex.side, ex.price, st.spec.ctx_scale)
        trades.append(
            t.model_copy(
                update={"post_exit_move_pct": 100 * move / ex.price if move is not None else None}
            )
        )
    bar_of = {int(bars.close_time[i]): i for i in range(len(bars))}
    raw = list(st.decisions)
    if st.mode == "free":  # D-029: observation snapshots become scheduled events
        from quorum.sim.free import observation_events

        raw = sorted(
            observation_events(st, bars) + raw,
            key=lambda d: (d.as_of, d.trigger != "scheduled"),
        )
        raw = [d.model_copy(update={"seq": n}) for n, d in enumerate(raw)]
    decisions = []
    for d in raw:
        ctx = d.context
        pos = d.state_before.position
        if ctx.adverse_atr is not None and pos.side and ctx.atr:
            b = bar_of.get(int(d.as_of.timestamp() * 1000))
            move = (
                _best_move(bars, b, pos.side, float(bars.close[b]), st.spec.ctx_scale)
                if b is not None
                else None
            )
            if move is not None:
                ctx = ctx.model_copy(update={"recovery_atr": move / ctx.atr})
        decisions.append(d.model_copy(update={"context": ctx}))

    account = AccountInfo(
        starting_balance=st.account_size, currency="USDT", balance_provenance="reported"
    )
    caps = compute_capabilities(trades, account) | {
        "non_trade_decisions",
        "market_context",
        "post_path",
    }
    if st.mode == "guided":  # free play: decision time depends on the replay speed (D-029)
        caps.add("latency")
    if any(
        d.intent.planned_stop is not None or d.intent.planned_target is not None for d in decisions
    ):
        caps.add("planned_entries")
    digest = hashlib.sha256(st.spec.model_dump_json().encode()).hexdigest()
    return CanonicalSession(
        session_id=st.run_id,
        mode="simulation",
        source=SourceInfo(
            kind="sim", preset=st.profile_id, filename=st.spec.scenario_id, sha256=digest
        ),
        account=account,
        capabilities=caps,
        trades=sorted(trades, key=lambda t: (t.opened_at, t.trade_id)),
        decisions=decisions,
        data_origin=data_origin,
        created_at=datetime.now(UTC),
    )
