"""Prop check for simulator sessions: exact to the bar (PROP_RULES §3 "sim mode is exact").

Targets, phases, minimum days and consistency come from the closed-trade replay
(`evaluate`). Breaches come from replaying the live equity checks over every bar's
mark-to-market (`live_update`), scaled from the simulated account to the profile's size.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from quorum import rules
from quorum.engine.context import build_context
from quorum.engine.prop.attribution import attribute
from quorum.engine.prop.evaluator import _UNITS, JOURNAL_NOTE, evaluate
from quorum.engine.prop.live import LiveState, live_update
from quorum.engine.prop.timeline import build_timeline, reset_offset, trading_day
from quorum.ingestion.parse import get_tz
from quorum.schemas.canonical import CanonicalSession
from quorum.schemas.prop import Breach, PropResult, RuleSet
from quorum.sim.engine import BarMark

SIM_NOTE = (
    "Simulator session: equity was checked on every bar at its worst intrabar price, "
    "including open positions, so breaches are exact to the bar."
)
LIVE_UNITS = {**_UNITS, "max_open_risk": "% of account size in floating loss"}
LIVE_ONLY = ("max_open_risk", "weekend_holding", "daily_loss")


def _ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def live_breach(rs: RuleSet, marks: Sequence[BarMark], sim_account_size: float) -> LiveState:
    """Replay the live checks over the stored bar marks, scaled to the profile's size."""
    f = rs.account_size / sim_account_size
    tz, off = get_tz(rs.day_boundary_tz), reset_offset(rs)
    st = LiveState.begin(rs.account_size)
    for m in marks:
        st = live_update(
            rs,
            st,
            bar=m.bar,
            day=trading_day(_ms(m.close_ms), tz, off).toordinal(),
            balance=m.balance * f,
            equity_close=m.equity_close * f,
            equity_worst=m.equity_worst * f,
            floating_worst=m.floating_worst * f,
            weekend_open=m.in_position and _ms(m.open_ms).weekday() >= 5,
        )
        if st.breach is not None:
            break
    return st


def evaluate_sim(
    session: CanonicalSession,
    rs: RuleSet,
    marks: Sequence[BarMark],
    sim_account_size: float,
    *,
    seed: int = rules.DEFAULT_SEED,
    paths: int = rules.PROP_MC_PATHS,
    now: datetime | None = None,
) -> PropResult:
    result = evaluate(session, rs, sizing="return_scaled", seed=seed, paths=paths, now=now)
    result.notes = [SIM_NOTE if n == JOURNAL_NOTE else n for n in result.notes]
    result.not_evaluable = {k: v for k, v in result.not_evaluable.items() if k not in LIVE_ONLY}
    st = live_breach(rs, marks, sim_account_size)
    if st.breach is None:
        return result

    b = st.breach
    at = _ms(next(m.close_ms for m in marks if m.bar == b.bar))
    ctx = build_context(session, seed=seed)
    tl = build_timeline(ctx, rs, "return_scaled")
    # the trade that was open when the limit broke, else the last one closed before it
    # (forced closes count here; the closed-trade timeline leaves them out)
    trades = sorted(session.trades, key=lambda t: (t.closed_at, t.trade_id))
    hit = next((t for t in trades if t.opened_at <= at <= t.closed_at), None) or next(
        (t for t in reversed(trades) if t.closed_at <= at), None
    )
    event = next((k for k, t in enumerate(tl.trades) if hit and t.trade_id == hit.trade_id), None)
    unit = LIVE_UNITS.get(b.rule, "%")
    refs = [hit.trade_id] if hit is not None else []
    result.status = "failed"
    for ph in result.phases:
        if ph.status == "in_progress":
            ph.status = "failed"
    result.breach = Breach(
        rule=b.rule,  # live rules are a subset of RuleName
        phase=next((p.name for p in result.phases if p.status == "failed"), rs.phases[0].name),
        trade_id=refs[0] if refs else "none",
        at=at,
        value=ctx.factory.observed(b.value_pct, unit, n_obs=b.bar + 1, refs=refs),
        limit=b.limit,
        unit=unit,
    )
    if event is not None:
        f = rs.account_size / sim_account_size
        pnls = [(t.realized_pnl or 0.0) * f for t in tl.trades]
        result.attribution = attribute(ctx, tl, event, pnls)
    return result
