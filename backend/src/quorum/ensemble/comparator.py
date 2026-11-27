"""You vs personas (P6c, ENSEMBLE_SPEC_P6 §4, METRICS.md §5).

Two deterministic methods; both return `Measured` scores worded "your decisions resemble ...",
never a label of the person:

- archetype similarity (any session): equal-weight mean of each persona's defining metrics from the
  session's own report, behind the METRICS.md §1 journal gate;
- policy fit (simulator sessions, pooled): at each of the user's decision points, the probability
  each persona's π gives the user's actual action; similarity = geometric mean probability
  (D-039), behind the simulator gate (>= 30 scored decisions over >= 3 scenarios).
"""

from __future__ import annotations

import statistics
from collections.abc import Sequence
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

from quorum import rules
from quorum.engine.behavioral.indices import _input_measured, scale
from quorum.engine.evidence import MeasuredFactory, bootstrap_ci
from quorum.ensemble.audit import BENCHMARK, DEFINING, RISK_INDICES
from quorum.ensemble.policy import MarketView, compute_policy
from quorum.ensemble.schemas import ALL_PERSONAS, PersonaSpec, PersonaState, load_persona
from quorum.market.bars import Bars
from quorum.market.snapshot import visible
from quorum.schemas.canonical import CanonicalSession, DecisionEvent
from quorum.schemas.measured import Measured, Strength
from quorum.schemas.report import MetricResult, Report
from quorum.sim.scenario import MarketContext, build_context

GATE_TRADES, GATE_DAYS, GATE_WINS, GATE_LOSSES = 30, 10, 8, 8  # METRICS.md §1 (journal)
GATE_DECISIONS, GATE_SCENARIOS = 30, 3  # METRICS.md §1 (simulator)
PROB_FLOOR = 0.01  # D-039: an action the persona never takes still scores, low [assumption]
MIN_COVERAGE = 0.6
MIN_MODERATE = 2
PRIMARY_MARGIN = 0.15
LOSS_HOLDING_PAIR = frozenset({"hopium_holder", "narrative_maxi"})
_ORDER: dict[Strength, int] = {"insufficient": 0, "weak": 1, "moderate": 2, "strong": 3}

NONE_BELOW = 0.2  # D-039: top pattern below this -> no persona pattern stands out [assumption]
Label = Literal["primary", "mixed", "loss_holding_pattern", "none"]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class PersonaScore(_M):
    persona: str
    display: str
    similarity: Measured
    coverage: Measured
    shown: bool
    reason: str | None = None


class Comparison(_M):
    method: Literal["archetype_similarity", "policy_fit"]
    gate_passed: bool
    gate_reason: str | None
    scores: list[PersonaScore]  # shown first, highest similarity first
    # D-039: archetype similarity ranks the 7 pattern personas only; closeness to the benchmark
    # (low risk indices, high patience) is on another footing and reported here instead
    benchmark: PersonaScore | None = None
    label: Label | None
    top: str | None
    runner_up: str | None
    margin: Measured | None
    summary: str
    n_sessions: int
    n_scored: int  # trades (archetype) or decision points (policy fit)
    n_scenarios: int


def _rank_and_label(
    scores: list[PersonaScore], f: MeasuredFactory, none_below: float | None = None
) -> tuple[list[PersonaScore], Label | None, str | None, str | None, Measured | None]:
    shown = sorted(
        (s for s in scores if s.shown and s.similarity.value is not None),
        key=lambda s: -(s.similarity.value or 0.0),
    )
    rest = [s for s in scores if s not in shown]
    if len(shown) < 2:
        top = shown[0].persona if shown else None
        weak = (
            none_below is not None
            and bool(shown)
            and (shown[0].similarity.value or 0.0) < none_below
        )
        return [*shown, *rest], "none" if weak else None, top, None, None
    a, b = shown[0], shown[1]
    gap = (a.similarity.value or 0.0) - (b.similarity.value or 0.0)
    margin = f.computed(
        round(gap, 4),
        "similarity difference",
        kind="score",
        n_obs=a.similarity.n_obs,
        forced_strength=a.similarity.evidence_strength
        if a.similarity.evidence_strength != "insufficient"
        else "weak",
    )
    if none_below is not None and (a.similarity.value or 0.0) < none_below:
        label: Label = "none"
    elif {a.persona, b.persona} == LOSS_HOLDING_PAIR:
        label = "loss_holding_pattern"
    else:
        label = "primary" if gap >= PRIMARY_MARGIN else "mixed"
    return [*shown, *rest], label, a.persona, b.persona, margin


def _summary(c_scores: list[PersonaScore], label: Label | None, gate_reason: str | None) -> str:
    if gate_reason:
        return f"Not enough data to compare your decisions with the personas yet: {gate_reason}."
    shown = [s for s in c_scores if s.shown]
    if not shown:
        return "Your data does not measure enough of any persona's defining patterns to compare."

    def fmt(s: PersonaScore) -> str:
        return f"{s.display} ({s.similarity.value:.2f})"

    if label is None:
        return f"Only one persona can be compared: your decisions resemble {fmt(shown[0])}."
    if label == "none":
        return (
            f"None of the persona patterns shows clearly in your data (highest: {fmt(shown[0])})."
        )
    if label == "loss_holding_pattern":
        return (
            "Your decisions resemble a loss-holding pattern: Hopium Holder and Narrative Maxi "
            "score highest and cannot be told apart without data about your trade thesis."
        )
    if label == "primary":
        return f"Your decisions resemble {fmt(shown[0])} most, ahead of {fmt(shown[1])}."
    return (
        "Your decisions resemble several patterns about equally: "
        + ", ".join(fmt(s) for s in shown[:3])
        + "."
    )


# ---------------- archetype similarity (METRICS.md §5) ----------------


def _metric_score(mid: str, report: Report) -> Measured | None:
    """A defining metric on a 0-1 scale: indices as they are; features through the anchors of the
    index that uses them (F20, used by none, as its share)."""
    if not mid.startswith("F"):
        r = next((x for x in report.indices if x.id == mid), None)
        return r.measured if r else None
    feats: dict[str, MetricResult] = {x.id: x for x in report.behavioral}
    for inputs in rules.INDEX_INPUTS.values():
        for key, (a, b) in inputs.items():
            if key.split(".")[0] == mid and not key.endswith(".negative"):
                m, _ = _input_measured(key, feats)
                if m is None or m.status != "computed" or m.value is None:
                    return m
                return m.model_copy(update={"value": scale(m.value, a, b)})
    r = feats.get(mid)
    return r.measured if r else None


def _defining(persona: str) -> list[tuple[str, bool]]:
    """(metric, inverted): the benchmark is similar when risk is low and patience high."""
    if persona == BENCHMARK:
        return [(m, True) for m in RISK_INDICES] + [("patience", False)]
    return [(m, False) for m in DEFINING[persona]]


def _gate_journal(session: CanonicalSession) -> str | None:
    trades = [t for t in session.trades if not t.is_forced_close]
    wins = sum(t.outcome == "win" for t in trades)
    losses = sum(t.outcome == "loss" for t in trades)
    dated = all(t.field_provenance.get("closed_at") != "missing" for t in trades)
    days = len({t.closed_at.date() for t in trades}) if dated else 0
    parts = []
    if len(trades) < GATE_TRADES:
        parts.append(f"needs {GATE_TRADES - len(trades)} more closed trades")
    if not dated:
        parts.append("needs trade dates (this history has none)")
    elif days < GATE_DAYS:
        parts.append(f"needs {GATE_DAYS - days} more trading days")
    if wins < GATE_WINS:
        parts.append(f"needs {GATE_WINS - wins} more wins")
    if losses < GATE_LOSSES:
        parts.append(f"needs {GATE_LOSSES - losses} more losses")
    return "; ".join(parts) or None


def archetype_similarity(
    session: CanonicalSession, report: Report, slugs: Sequence[str] = ALL_PERSONAS
) -> Comparison:
    f = MeasuredFactory(session.data_origin)
    gate = _gate_journal(session)
    scores: list[PersonaScore] = []
    for slug in slugs:
        spec = load_persona(slug)
        defs = _defining(slug)
        used: list[tuple[float, Measured]] = []
        for mid, inverted in defs:
            m = _metric_score(mid, report)
            if m is None or m.status != "computed" or m.value is None:
                continue
            used.append((1.0 - m.value if inverted else m.value, m))
        cov = len(used) / len(defs)
        coverage = f.computed(
            round(cov, 4), "share of defining metrics", n_obs=len(defs), forced_strength="strong"
        )
        moderate = sum(_ORDER[m.evidence_strength] >= _ORDER["moderate"] for _, m in used)
        reason = None
        if not used:
            reason = "none of its defining patterns can be measured from this data"
        elif cov < MIN_COVERAGE:
            reason = (
                f"only {len(used)} of {len(defs)} defining patterns measurable "
                f"(needs {MIN_COVERAGE:.0%})"
            )
        elif moderate < MIN_MODERATE:
            reason = f"fewer than {MIN_MODERATE} defining patterns with at least moderate evidence"
        if used:
            weakest = min((m.evidence_strength for _, m in used), key=_ORDER.__getitem__)
            sim = f.computed(
                round(statistics.fmean(v for v, _ in used), 4),
                "similarity 0-1",
                kind="score",
                n_obs=min(m.n_obs for _, m in used),
                forced_strength=weakest if weakest != "insufficient" else "weak",
            )
        else:
            sim = f.missing("not_computable", reason or "", "similarity 0-1", kind="score")
        shown = gate is None and reason is None
        scores.append(
            PersonaScore(
                persona=slug,
                display=spec.display,
                similarity=sim,
                coverage=coverage,
                shown=shown,
                reason=gate if gate else reason,
            )
        )
    bench = next((x for x in scores if x.persona == BENCHMARK), None)
    patterns = [x for x in scores if x.persona != BENCHMARK]
    ranked, label, top, runner, margin = _rank_and_label(patterns, f, NONE_BELOW)
    trades = [t for t in session.trades if not t.is_forced_close]
    return Comparison(
        method="archetype_similarity",
        gate_passed=gate is None,
        gate_reason=gate,
        scores=ranked,
        label=label if gate is None else None,
        top=top if gate is None else None,
        runner_up=runner if gate is None else None,
        margin=margin if gate is None else None,
        summary=_summary(ranked, label, gate),
        n_sessions=1,
        n_scored=len(trades),
        n_scenarios=0,
        benchmark=bench,
    )


# ---------------- policy fit (simulator sessions) ----------------


def user_action(d: DecisionEvent) -> str | None:
    """The user's decision in the persona action space (ENSEMBLE_SPEC_P6 §4a)."""
    if d.action in ("ENTER_LONG", "ENTER_SHORT", "STAND_ASIDE", "HOLD", "ADD", "EXIT"):
        return d.action
    if d.action == "REDUCE":
        return "EXIT"  # a partial exit is an exit for the persona model
    if d.action == "MOVE_STOP":
        from quorum.engine.behavioral.sim_features import _loosened

        return "MOVE_STOP_AWAY" if _loosened(d) else "HOLD"  # tightening = managing the hold
    return None


def _view(bars: Bars, ctx: MarketContext, as_of_ms: int) -> MarketView | None:
    """The market as a persona sees it at the last 15-minute candle closed by the decision."""
    i = len(visible(bars, as_of_ms)) - 1
    if i < 96:
        return None
    c = bars.close
    sq = float(ctx.setup_quality[i])
    move = ctx.move_atr(c, i, 16)
    return MarketView(
        setup_quality=sq if np.isfinite(sq) else 0.0,
        trend=int(ctx.trend[i]),
        ret_4h=float((c[i] / c[i - 16] - 1) * 100),
        ret_24h=float((c[i] / c[i - 96] - 1) * 100),
        vol_regime=ctx.vol_regime[i],
        move_atr_4h=move if move is not None else 0.0,
    )


def decision_state(
    d: DecisionEvent, prev_r: float | None, last_dir: str | None, peak: float
) -> PersonaState:
    pos = d.state_before.position
    r_open: float | None = None
    if pos.side is not None:
        atr = d.context.atr or 0.0
        unreal = pos.unrealized_pct / 100.0 * d.state_before.equity
        r_open = unreal / (pos.qty * atr) if pos.qty > 0 and atr > 0 else 0.0
    lo = d.state_before.last_outcome
    last = lo.type if lo.type in ("win", "loss") else None
    since = lo.dps_ago if lo.dps_ago is not None else 99
    dd = (peak - d.state_before.equity) / peak * 100 if peak > 0 else 0.0
    streak = d.state_before.streak.losses
    if pos.side is None:
        kind = (
            "flat_in_drawdown"
            if dd >= 5
            else "flat_after_losses"
            if streak >= 2 and since <= 4
            else "flat_after_loss"
            if last == "loss" and since <= 4
            else "flat"
        )
    else:
        kind = "long_underwater" if (r_open or 0.0) < 0 else "long_in_profit"
    return PersonaState(
        kind=kind,
        label=kind,
        position=pos.side or "flat",
        r_open=r_open,
        deepening=r_open is not None and prev_r is not None and r_open < prev_r,
        last_trade_dir=last_dir,
        last_outcome=last,
        steps_since_last=since,
        losses_in_row=streak,
        drawdown_pct=round(max(0.0, dd), 3),
    )


def policy_fit(
    sessions: Sequence[tuple[CanonicalSession, Bars]], slugs: Sequence[str] = ALL_PERSONAS
) -> Comparison:
    """`sessions`: each simulator session with 15-minute candles covering it."""
    origin = "real" if all(s.data_origin == "real" for s, _ in sessions) else "synthetic"
    f = MeasuredFactory(origin)  # type: ignore[arg-type]
    specs: list[PersonaSpec] = [load_persona(s) for s in slugs]
    probs: dict[str, list[float]] = {p.slug: [] for p in specs}
    scenarios: set[str] = set()
    for session, bars in sessions:
        ctx = build_context(bars)
        prev_r: float | None = None
        peak = 0.0
        closed = sorted(session.trades, key=lambda t: t.closed_at)
        for d in sorted(session.decisions, key=lambda x: x.as_of):
            peak = max(peak, d.state_before.equity)
            if d.trigger == "user_initiated" or d.is_practice:
                continue
            act = user_action(d)
            mv = _view(bars, ctx, int(d.as_of.timestamp() * 1000))
            if act is None or mv is None:
                continue
            done = [t for t in closed if t.closed_at <= d.as_of]
            st = decision_state(d, prev_r, done[-1].side if done else None, peak)
            prev_r = st.r_open
            allowed = st.position == "flat"
            if allowed != (act in ("ENTER_LONG", "ENTER_SHORT", "STAND_ASIDE")):
                continue  # action and state disagree (should not happen in the simulator)
            for p in specs:
                probs[p.slug].append(compute_policy(p, st, mv).pi.get(act, 0.0))
            if d.scenario_id:
                scenarios.add(d.scenario_id)
    n = len(next(iter(probs.values()))) if probs else 0
    parts = []
    if n < GATE_DECISIONS:
        parts.append(f"needs {GATE_DECISIONS - n} more simulator decisions")
    if len(scenarios) < GATE_SCENARIOS:
        parts.append(f"needs {GATE_SCENARIOS - len(scenarios)} more simulator scenarios")
    gate = "; ".join(parts) or None
    scores: list[PersonaScore] = []
    for p in specs:
        # D-039: likelihood, not the plain mean - the geometric mean probability the persona
        # gives your actions, with a floor for actions it would never take
        logs = np.log(np.maximum(np.array(probs[p.slug]), PROB_FLOOR))
        if n >= 2:
            lo, hi, _ = bootstrap_ci(
                [logs],
                lambda x: float(np.exp(np.mean(x))),
                seed=rules.DEFAULT_SEED,
                vectorized=lambda x: np.exp(x.mean(1)),
            )
            sim = f.computed(
                round(float(np.exp(logs.mean())), 4),
                "typical probability",
                kind="score",
                n_obs=n,
                min_n=GATE_DECISIONS if gate is None else 2,
                ci=(lo, hi),
                seed=rules.DEFAULT_SEED,
            )
        else:
            sim = f.missing(
                "insufficient_data", "no scored decisions", "typical probability", kind="score"
            )
        coverage = f.computed(
            1.0, "share of defining metrics", n_obs=max(1, n), forced_strength="strong"
        )
        scores.append(
            PersonaScore(
                persona=p.slug,
                display=p.display,
                similarity=sim,
                coverage=coverage,
                shown=gate is None and sim.status == "computed",
                reason=gate,
            )
        )
    ranked, label, top, runner, margin = _rank_and_label(scores, f)
    return Comparison(
        method="policy_fit",
        gate_passed=gate is None,
        gate_reason=gate,
        scores=ranked,
        label=label if gate is None else None,
        top=top if gate is None else None,
        runner_up=runner if gate is None else None,
        margin=margin if gate is None else None,
        summary=_summary(ranked, label, gate),
        n_sessions=len(sessions),
        n_scored=n,
        n_scenarios=len(scenarios),
    )
