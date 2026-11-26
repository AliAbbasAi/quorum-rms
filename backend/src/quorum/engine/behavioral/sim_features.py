"""Simulator-only behavioral features (METRICS.md §2, sim variants; thresholds in rules.py, D-028).

They need decision points with hidden market context (`non_trade_decisions`, `market_context`),
decision latency (`latency`) or bars after a decision (`post_path`). On journals they return
not_computable with the reason; on simulated sessions they are measured from the decisions.
Evidence refs are trade ids where a trade exists, so the evidence drawer can list them.
"""

from __future__ import annotations

from collections import Counter

import numpy as np

from quorum import rules
from quorum.engine.behavioral.features import NO_TIMING, _result, _stat_ci, _too_few, _unavailable
from quorum.engine.context import Context
from quorum.schemas.canonical import CanonicalTrade, DecisionEvent
from quorum.schemas.report import MetricResult

NEEDS_SIM = "needs decision points from the replay simulator"
NEEDS_POST = "needs prices after each exit (simulator sessions)"


def _decisions(ctx: Context) -> list[DecisionEvent]:
    return [d for d in ctx.session.decisions if not d.is_practice]


def _trade_of_decision(ctx: Context) -> dict[str, str]:
    return {t.entry_decision_id: t.trade_id for t in ctx.trades if t.entry_decision_id}


def _filled_entry(d: DecisionEvent) -> bool:
    return d.action in ("ENTER_LONG", "ENTER_SHORT") and d.execution.result == "filled"


def f13_chase_entries(ctx: Context) -> MetricResult:
    fid, label = "F13", "Entries made after a large move in the same direction"
    if not ctx.has("market_context"):
        return _unavailable(ctx, fid, label, "share", "needs market context (simulator sessions)")
    to_trade = _trade_of_decision(ctx)
    entries = [d for d in _decisions(ctx) if _filled_entry(d) and d.context.move_atr is not None]
    flags = []
    refs: list[str] = []
    for d in entries:
        direction = 1.0 if d.action == "ENTER_LONG" else -1.0
        hit = direction * (d.context.move_atr or 0.0) >= rules.SIM_CHASE_ATR
        flags.append(hit)
        if hit and d.event_id in to_trade:
            refs.append(to_trade[d.event_id])
    m = ctx.factory.proportion(
        sum(flags), len(flags), min_n=rules.MIN_N[fid][0], noun="entries", refs=refs
    )
    return _result(
        fid,
        label,
        m,
        notes=[
            f"chase = entry after a move of at least {rules.SIM_CHASE_ATR:g} x ATR in the entry "
            f"direction over the prior {rules.SIM_CHASE_BARS} bars"
        ],
    )


def _points(ctx: Context) -> list[DecisionEvent]:
    """Decision or observation points (scheduled / post-outcome), not the trader's own orders
    in free play (D-029); in guided mode every event is one of these."""
    return [d for d in _decisions(ctx) if d.trigger != "user_initiated"]


def _flat_dps(ctx: Context) -> list[DecisionEvent]:
    return [
        d
        for d in _points(ctx)
        if d.state_before.position.side is None and d.context.setup_quality is not None
    ]


def f14_setup_skip(ctx: Context) -> MetricResult:
    fid, label = "F14", "Valid setups passed up"
    if not ctx.has("non_trade_decisions"):
        return _unavailable(ctx, fid, label, "share", NEEDS_SIM)
    valid = [d for d in _flat_dps(ctx) if (d.context.setup_quality or 0) >= rules.SIM_VALID_SETUP]
    skips = [d.action == "STAND_ASIDE" for d in valid]
    m = ctx.factory.proportion(
        sum(skips), len(skips), min_n=rules.MIN_N[fid][0], noun="decision points with a valid setup"
    )
    return _result(
        fid,
        label,
        m,
        {"skip": m},
        ["share of valid-setup decision points (while flat) answered by standing aside"],
    )


def f15_selectivity_sim(ctx: Context) -> MetricResult:
    fid, label = "F15", "Standing aside when there is no setup"
    none = [d for d in _flat_dps(ctx) if (d.context.setup_quality or 0) < rules.SIM_NO_SETUP]
    aside = [d.action == "STAND_ASIDE" for d in none]
    m = ctx.factory.proportion(
        sum(aside), len(aside), min_n=rules.MIN_N["F15"][0], noun="decision points without a setup"
    )
    return _result(
        fid,
        label,
        m,
        notes=[
            "simulator variant: share of no-setup decision points "
            "(while flat) answered by standing aside"
        ],
    )


def f16_decision_latency(ctx: Context) -> MetricResult:
    fid, label = "F16", "Time taken to decide"
    unit = "milliseconds"
    if not ctx.has("latency"):
        why = (
            "not measured in replay mode: decision time depends on the replay speed"
            if ctx.session.mode == "simulation"
            else NEEDS_SIM
        )
        return _unavailable(ctx, fid, label, unit, why)
    lat = np.asarray(
        [d.decision_latency_ms for d in _decisions(ctx) if d.decision_latency_ms is not None],
        dtype=float,
    )
    need = rules.MIN_N[fid][0]
    if lat.size < need:
        return _too_few(
            ctx,
            fid,
            label,
            unit,
            f"needs {need - lat.size} more timed decisions (have {lat.size}, need {need})",
            int(lat.size),
        )
    m = _stat_ci(
        ctx,
        [lat],
        lambda a: float(np.median(a)),
        float(np.median(lat)),
        unit,
        int(lat.size),
        need,
        relative=True,
        vec=lambda a: np.median(a, 1),
    )
    return _result(fid, label, m, notes=["median time from a decision point appearing to submit"])


def _move_pct(t: CanonicalTrade) -> float:
    s = 1.0 if t.side == "long" else -1.0
    return float(100 * s * (t.exit_price - t.entry_price) / t.entry_price)


def f17_post_exit_continuation(ctx: Context) -> MetricResult:
    fid, label = "F17", "Winning exits where price kept going"
    if not ctx.has("post_path"):
        return _unavailable(ctx, fid, label, "share", NEEDS_POST)
    wins = [t for t in ctx.trades if t.outcome == "win" and t.post_exit_move_pct is not None]
    flags = [(t.post_exit_move_pct or 0) >= _move_pct(t) for t in wins]
    refs = [t.trade_id for t, f in zip(wins, flags, strict=True) if f]
    m = ctx.factory.proportion(
        sum(flags), len(flags), min_n=rules.MIN_N[fid][0], noun="winning trades", refs=refs
    )
    return _result(
        fid,
        label,
        m,
        notes=[
            f"price moved at least as far again within {rules.SIM_RECOVERY_BARS} bars after exit"
        ],
    )


def _shock_dps(ctx: Context) -> list[DecisionEvent]:
    return [
        d
        for d in _points(ctx)
        if d.state_before.position.side is not None
        and (d.context.adverse_atr or 0) >= rules.SIM_SHOCK_ATR
    ]


def f19_shock_response(ctx: Context) -> MetricResult:
    fid, label = "F19", "Holding on after a sharp move against the position"
    if not (ctx.has("market_context") and ctx.has("non_trade_decisions")):
        return _unavailable(ctx, fid, label, "share", NEEDS_SIM)
    shocks = _shock_dps(ctx)
    held = [d.action in ("HOLD", "ADD", "MOVE_STOP") for d in shocks]
    m = ctx.factory.proportion(
        sum(held),
        len(held),
        min_n=rules.MIN_N[fid][0],
        noun="decision points after a sharp adverse move",
    )
    counts = Counter(d.action for d in shocks)
    comps = {"hold_rate": m}
    for act in ("HOLD", "ADD", "REDUCE", "EXIT", "MOVE_STOP"):
        if shocks:
            comps[f"share_{act.lower()}"] = ctx.factory.observed(
                counts.get(act, 0) / len(shocks),
                "share",
                n_obs=len(shocks),
                min_n=rules.MIN_N[fid][0],
                kind="metric",
            )
    return _result(
        fid,
        label,
        m,
        comps,
        [
            f"sharp move = at least {rules.SIM_SHOCK_ATR:g} x ATR against the position "
            f"over the last {rules.SIM_SHOCK_BARS} bars; hold = HOLD, ADD or MOVE_STOP"
        ],
    )


def f20_panic_exits(ctx: Context) -> MetricResult:
    fid, label = "F20", "Exits after a sharp move that then recovered"
    if not ctx.has("post_path"):
        return _unavailable(ctx, fid, label, "share", NEEDS_POST)
    exits = [
        d
        for d in _shock_dps(ctx)
        if d.action in ("EXIT", "REDUCE") and d.context.recovery_atr is not None
    ]
    flags = [(d.context.recovery_atr or 0) >= rules.SIM_RECOVERY_ATR for d in exits]
    m = ctx.factory.proportion(
        sum(flags), len(flags), min_n=rules.MIN_N[fid][0], noun="exits after a sharp adverse move"
    )
    return _result(
        fid,
        label,
        m,
        notes=[
            f"recovered = price moved back at least {rules.SIM_RECOVERY_ATR:g} x ATR within "
            f"{rules.SIM_RECOVERY_BARS} bars"
        ],
    )


def f21_capture_ratio(ctx: Context) -> MetricResult:
    fid, label = "F21", "Share of the best move captured on winners"
    unit = "share"
    if not ctx.has("market_context"):
        return _unavailable(ctx, fid, label, unit, "needs prices while the trade was open")
    wins = [t for t in ctx.trades if t.outcome == "win" and (t.mfe_pct or 0) > 0]
    need = rules.MIN_N[fid][0]
    if len(wins) < need:
        return _too_few(
            ctx,
            fid,
            label,
            unit,
            f"needs {need - len(wins)} more winning trades (have {len(wins)}, need {need})",
            len(wins),
        )
    ratios = np.asarray([min(1.0, max(0.0, _move_pct(t) / (t.mfe_pct or 1))) for t in wins])
    m = _stat_ci(
        ctx,
        [ratios],
        lambda a: float(a.mean()),
        float(ratios.mean()),
        unit,
        len(wins),
        need,
        refs=[t.trade_id for t in wins],
        vec=lambda a: a.mean(1),
    )
    return _result(fid, label, m, notes=["realised move / best move while open, winners only"])


def f22_plan_adherence(ctx: Context) -> MetricResult:
    fid, label = "F22", "Trades that ended at the planned stop or target"
    if not ctx.has("planned_entries"):
        return _unavailable(ctx, fid, label, "share", "needs a planned stop or target per trade")
    planned = [
        t
        for t in ctx.trades
        if (t.stop_price is not None or t.target_price is not None)
        and t.exit_reason != "forced_end"
    ]
    flags = [t.exit_reason in ("stop", "target") for t in planned]
    refs = [t.trade_id for t, f in zip(planned, flags, strict=True) if not f]
    m = ctx.factory.proportion(
        sum(flags), len(flags), min_n=rules.MIN_N[fid][0], noun="trades with a plan", refs=refs
    )
    return _result(fid, label, m, notes=["evidence lists the trades closed some other way"])


SIM_FEATURES = (
    f13_chase_entries,
    f14_setup_skip,
    f16_decision_latency,
    f17_post_exit_continuation,
    f19_shock_response,
    f20_panic_exits,
    f21_capture_ratio,
    f22_plan_adherence,
)

__all__ = ["NO_TIMING", "SIM_FEATURES", "f15_selectivity_sim"]
