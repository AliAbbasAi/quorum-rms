"""Persona audit (PERSONAS.md §7, ENSEMBLE_SPEC_P6 §3, D-037): each persona plays the guided
simulator in `policy_only` on real candle windows, its sessions are pooled and profiled by the same
report engine humans get, then three checks run: direction, distinctness, identifiability.

Behaviour is scripted, so every output is `data_origin = "synthetic"` (only prices are real)."""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import numpy as np

from quorum.ensemble.policy import MarketView, compute_policy
from quorum.ensemble.schemas import (
    ALL_PERSONAS,
    FLAT_ACTIONS,
    POSITION_ACTIONS,
    Action,
    PersonaSpec,
    PersonaState,
    PolicyOutput,
    load_persona,
)
from quorum.market.bars import Bars
from quorum.report.build import build_report
from quorum.schemas.canonical import CanonicalSession, CanonicalTrade, DecisionEvent
from quorum.schemas.report import Report
from quorum.sim.engine import DecisionIn, SimState, decide, new_state
from quorum.sim.finalize import finalize
from quorum.sim.scenario import MarketContext, ScenarioSpec, build_context_for

ACCOUNT = 10_000.0
SIZES = (25, 50, 100, 200, 400)
BASE_SIZE_PCT = 50  # size multiplier 1.0 = 50% of equity [assumption]
STOP_ATR = 2.0  # nearest simulator option to the personas' 1.5 ATR stop
WIDE_STOP_ATR = 3.0  # MOVE_STOP_AWAY: the widest simulator stop
BENCHMARK = "stable_professional"
BUCKETS = ("flat", "profit", "losing")
JS_MIN = 0.05  # nats, every pair (D-037)
CLASSIFIER_MIN = 0.25  # 2x chance for 8 personas (D-037)

# PERSONAS.md §2 defining indices; F-ids are behavioral features (higher = more of the pattern)
DEFINING: dict[str, tuple[str, ...]] = {
    "revenge_trader": ("revenge_tendency", "risk_escalation", "stop_discipline_deficit"),
    "hopium_holder": ("loss_holding", "F12", "stop_discipline_deficit", "F19"),
    "hyper_scalper": ("overtrading", "F07"),
    "momentum_chaser": ("chasing", "F20"),
    "hesitant_perfectionist": ("hesitation", "patience"),
    "post_drawdown_cautious": ("post_drawdown_caution", "early_exit"),
    "narrative_maxi": ("loss_holding", "F12"),
}
RISK_INDICES = (
    "revenge_tendency",
    "loss_holding",
    "overtrading",
    "risk_escalation",
    "chasing",
    "sizing_instability",
    "stop_discipline_deficit",
)


@dataclass
class DPRecord:
    bucket: str
    action: str
    size_mult: float | None
    stop_set: bool


@dataclass
class SessionRun:
    persona: str
    scenario_id: str
    seed: int
    session: CanonicalSession
    records: list[DPRecord] = field(default_factory=list)


def _rng(*parts: object) -> np.random.Generator:
    h = hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()
    return np.random.default_rng(int(h[:16], 16))


def market_view(bars: Bars, ctx: MarketContext, b: int) -> MarketView:
    c = bars.close

    def ret(n: int) -> float:
        return float((c[b] / c[max(0, b - n)] - 1) * 100)

    sq = float(ctx.setup_quality[b])
    move = ctx.move_atr(c, b, 16)
    return MarketView(
        setup_quality=sq if np.isfinite(sq) else 0.0,
        trend=int(ctx.trend[b]),
        ret_4h=ret(16),
        ret_24h=ret(96),
        vol_regime=ctx.vol_regime[b],
        move_atr_4h=move if move is not None else 0.0,
    )


def persona_state(
    st: SimState, bars: Bars, ctx: MarketContext, prev_r: float | None
) -> PersonaState:
    """The persona's state at the current decision point, from the simulator's own state."""
    b = st.bar
    close = float(bars.close[b])
    trades = [t for t in st.trades if not t.is_forced_close]
    streak = 0
    for t in reversed(trades):
        if t.outcome != "loss":
            break
        streak += 1
    balance, peak = ACCOUNT, ACCOUNT
    for t in trades:
        balance += t.net_pnl
        peak = max(peak, balance)
    dd = (peak - balance) / peak * 100 if peak > 0 else 0.0
    last = st.last_outcome if st.last_outcome in ("win", "loss") else None
    since = st.dp_count - st.last_outcome_dp if st.last_outcome_dp is not None else 99
    pos = st.position
    r_open: float | None = None
    if pos is not None:
        sign = 1.0 if pos.side == "long" else -1.0
        unreal = (close - pos.avg_entry) * pos.qty * sign
        atr = float(ctx.atr[b]) if np.isfinite(ctx.atr[b]) else close * 0.01
        risk = pos.init_risk or pos.qty * atr
        r_open = unreal / risk if risk > 0 else 0.0
    if pos is None:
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
        position=pos.side if pos is not None else "flat",
        r_open=r_open,
        deepening=r_open is not None and prev_r is not None and r_open < prev_r,
        last_trade_dir=trades[-1].side if trades else None,
        last_outcome=last,
        steps_since_last=since,
        losses_in_row=streak,
        drawdown_pct=round(dd, 3),
    )


def _size_pct(mult: float) -> int:
    target = BASE_SIZE_PCT * mult
    return min(SIZES, key=lambda s: (abs(math.log(s / target)), s))


def to_decision(
    action: Action,
    spec: PersonaSpec,
    policy: PolicyOutput,
    st: SimState,
    rng: np.random.Generator,
) -> tuple[DecisionIn, float | None, bool]:
    """Map a persona action to a simulator decision (ENSEMBLE_SPEC_P6 §3)."""
    lo, hi = policy.size_bounds
    if action in ("ENTER_LONG", "ENTER_SHORT", "ADD"):
        mult = float(rng.uniform(lo, hi)) if hi > lo else lo
        if action == "ADD":
            return DecisionIn(action="ADD", size_pct_equity=_size_pct(mult)), mult, False
        stop = policy.stop_atr_mult is not None or bool(rng.random() < spec.parameters.d)
        target = 2 if spec.slug == BENCHMARK else None
        d = DecisionIn(
            action=action,
            size_pct_equity=_size_pct(mult),
            stop_atr_mult=STOP_ATR if stop else None,
            target_r=target if stop else None,
        )
        return d, mult, stop
    if action == "MOVE_STOP_AWAY":
        if st.position is None or st.position.stop is None:
            return DecisionIn(action="HOLD"), None, False  # no stop to move
        return DecisionIn(action="MOVE_STOP", stop_atr_mult=WIDE_STOP_ATR), None, True
    return DecisionIn(action=action), None, False


def _bucket(ps: PersonaState) -> str:
    if ps.position == "flat":
        return "flat"
    return "profit" if (ps.r_open or 0.0) >= 0 else "losing"


def play(
    spec: PersonaSpec, scenario: ScenarioSpec, bars: Bars, ctx: MarketContext, seed: int
) -> SessionRun:
    """One persona, one scenario, one seed: every decision point answered by the persona's π."""
    run_id = hashlib.sha256(f"{spec.slug}|{scenario.scenario_id}|{seed}".encode()).hexdigest()[:24]
    st = new_state(run_id, scenario, ACCOUNT)
    rng = _rng(spec.slug, scenario.scenario_id, seed)
    clock = scenario.start_ms
    prev_r: float | None = None
    records: list[DPRecord] = []
    while st.status == "active" and st.dp is not None:
        ps = persona_state(st, bars, ctx, prev_r)
        prev_r = ps.r_open
        policy = compute_policy(spec, ps, market_view(bars, ctx, st.bar))
        acts = [a for a in (*FLAT_ACTIONS, *POSITION_ACTIONS) if policy.pi.get(a, 0) > 0]
        probs = np.array([policy.pi[a] for a in acts])
        action = acts[int(rng.choice(len(acts), p=probs / probs.sum()))]
        d, mult, stop = to_decision(action, spec, policy, st, rng)
        records.append(DPRecord(_bucket(ps), action, mult, stop))
        if st.dp.shown_at_ms is None:
            st.dp.shown_at_ms = clock
        clock += int(rng.integers(2_000, 40_000))  # scripted thinking time (F16 is not audited)
        st = decide(st, bars, ctx, d, now_ms=clock)
        if st.position is None:
            prev_r = None
    session = finalize(st, bars, data_origin="synthetic")
    return SessionRun(spec.slug, scenario.scenario_id, seed, session, records)


def pool(runs: Sequence[SessionRun], session_id: str) -> CanonicalSession:
    """One session from many: each run is shifted to start a day after the previous one ends, so
    nothing (re-entry, streaks) can cross from one run into the next."""
    trades: list[CanonicalTrade] = []
    decisions: list[DecisionEvent] = []
    caps: set[str] = set()
    cursor = datetime(2020, 1, 1, tzinfo=UTC)
    for i, r in enumerate(runs):
        s = r.session
        times = [t.opened_at for t in s.trades] + [d.as_of for d in s.decisions]
        if not times:
            continue
        start = min(times)
        end = max([t.closed_at for t in s.trades] + [d.as_of for d in s.decisions])
        delta = cursor - start
        pre = f"r{i:04d}-"
        for t in s.trades:
            trades.append(
                t.model_copy(
                    update={
                        "trade_id": pre + t.trade_id,
                        "opened_at": t.opened_at + delta,
                        "closed_at": t.closed_at + delta,
                        "entry_decision_id": pre + t.entry_decision_id
                        if t.entry_decision_id
                        else None,
                        "exit_decision_id": pre + t.exit_decision_id
                        if t.exit_decision_id
                        else None,
                    }
                )
            )
        for d in s.decisions:
            decisions.append(
                d.model_copy(
                    update={
                        "event_id": pre + d.event_id,
                        "session_id": session_id,
                        "seq": len(decisions),
                        "as_of": d.as_of + delta,
                        "wall_clock_at": d.wall_clock_at + delta if d.wall_clock_at else None,
                    }
                )
            )
        caps |= set(s.capabilities)
        cursor = end + delta + timedelta(days=1)
    first = runs[0].session
    return first.model_copy(
        update={
            "session_id": session_id,
            "trades": trades,
            "decisions": decisions,
            "capabilities": caps,
            "data_origin": "synthetic",
        }
    )


def values(report: Report) -> dict[str, float | None]:
    """Index and feature values by id (None when not computed)."""
    out: dict[str, float | None] = {}
    for r in [*report.indices, *report.behavioral]:
        m = r.measured
        out[r.id] = m.value if m.status == "computed" else None
    return out


@dataclass
class DirectionCheck:
    persona: str
    metric: str
    persona_value: float | None
    benchmark_value: float | None
    result: str  # pass / fail / not testable


def direction_checks(vals: dict[str, dict[str, float | None]]) -> list[DirectionCheck]:
    bench = vals[BENCHMARK]
    out: list[DirectionCheck] = []
    for persona, metrics in DEFINING.items():
        for m in metrics:
            pv, bv = vals[persona].get(m), bench.get(m)
            res = "not testable" if pv is None or bv is None else "pass" if pv > bv else "fail"
            out.append(DirectionCheck(persona, m, pv, bv, res))
    for m in (*RISK_INDICES, "patience"):
        bv = bench.get(m)
        others = [vals[p].get(m) for p in vals if p != BENCHMARK]
        known = [x for x in others if x is not None]
        if bv is None or not known:
            res = "not testable"
        elif m == "patience":
            res = "pass" if bv >= max(known) else "fail"
        else:
            res = "pass" if bv <= min(known) else "fail"
        out.append(DirectionCheck(BENCHMARK, m, bv, None, res))
    return out


def action_dists(runs: Sequence[SessionRun]) -> dict[str, dict[str, Counter[str]]]:
    d: dict[str, dict[str, Counter[str]]] = {}
    for r in runs:
        by = d.setdefault(r.persona, {b: Counter() for b in BUCKETS})
        for rec in r.records:
            by[rec.bucket][rec.action] += 1
    return d


def _js(p: Counter[str], q: Counter[str]) -> float | None:
    np_, nq = sum(p.values()), sum(q.values())
    if not np_ or not nq:
        return None
    keys = set(p) | set(q)
    a = np.array([p[k] / np_ for k in keys])
    b = np.array([q[k] / nq for k in keys])
    m = (a + b) / 2

    def kl(x: np.ndarray) -> float:
        mask = x > 0
        return float(np.sum(x[mask] * np.log(x[mask] / m[mask])))

    return (kl(a) + kl(b)) / 2


def js_matrix(runs: Sequence[SessionRun]) -> dict[tuple[str, str], float | None]:
    """Mean JS divergence (nats) over the buckets both personas visited."""
    d = action_dists(runs)
    keys = sorted(d)
    out: dict[tuple[str, str], float | None] = {}
    for i, a in enumerate(keys):
        for b in keys[i + 1 :]:
            parts = [x for x in (_js(d[a][k], d[b][k]) for k in BUCKETS) if x is not None]
            out[(a, b)] = float(np.mean(parts)) if parts else None
    return out


FEATURE_ACTIONS = (
    ("flat", FLAT_ACTIONS),
    ("profit", POSITION_ACTIONS),
    ("losing", POSITION_ACTIONS),
)


def session_features(r: SessionRun) -> np.ndarray:
    feats: list[float] = []
    for bucket, acts in FEATURE_ACTIONS:
        recs = [x for x in r.records if x.bucket == bucket]
        n = len(recs)
        feats += [sum(1 for x in recs if x.action == a) / n if n else 0.0 for a in acts]
    sizes = [x.size_mult for x in r.records if x.size_mult is not None]
    entries = [x for x in r.records if x.action.startswith("ENTER")]
    feats.append(float(np.mean(sizes)) if sizes else 0.0)
    feats.append(sum(1 for x in entries if x.stop_set) / len(entries) if entries else 0.0)
    feats.append(len(entries) / max(1, len(r.records)))
    return np.array(feats)


def classify(runs: Sequence[SessionRun]) -> tuple[float, dict[str, Counter[str]]]:
    """Nearest-centroid on standardised session features, leave-one-scenario-out."""
    feats = np.array([session_features(r) for r in runs])
    y = [r.persona for r in runs]
    groups = [r.scenario_id for r in runs]
    confusion: dict[str, Counter[str]] = {p: Counter() for p in sorted(set(y))}
    correct = 0
    for g in sorted(set(groups)):
        train = [i for i, s in enumerate(groups) if s != g]
        test = [i for i, s in enumerate(groups) if s == g]
        mu = feats[train].mean(axis=0)
        sd = feats[train].std(axis=0)
        sd[sd == 0] = 1.0
        z = (feats - mu) / sd
        cents = {p: z[[i for i in train if y[i] == p]].mean(axis=0) for p in confusion}
        for i in test:
            pred = min(cents, key=lambda p: float(np.sum((z[i] - cents[p]) ** 2)))
            confusion[y[i]][pred] += 1
            correct += int(pred == y[i])
    return correct / len(runs), confusion


@dataclass
class AuditResult:
    personas: list[PersonaSpec]
    scenarios: list[ScenarioSpec]
    seeds: list[int]
    values: dict[str, dict[str, float | None]]
    n_trades: dict[str, int]
    n_decisions: dict[str, int]
    direction: list[DirectionCheck]
    js: dict[tuple[str, str], float | None]
    accuracy: float
    confusion: dict[str, Counter[str]]
    dists: dict[str, dict[str, Counter[str]]]

    @property
    def js_pass(self) -> bool:
        return all(v is not None and v >= JS_MIN for v in self.js.values())

    @property
    def classifier_pass(self) -> bool:
        return self.accuracy >= CLASSIFIER_MIN


def run_audit(
    windows: Sequence[tuple[ScenarioSpec, Bars]],
    seeds: Sequence[int],
    slugs: Sequence[str] = ALL_PERSONAS,
) -> AuditResult:
    personas = [load_persona(s) for s in slugs]
    ctxs = [(spec, bars, build_context_for(spec, bars)) for spec, bars in windows]
    runs: list[SessionRun] = []
    for p in personas:
        for spec, bars, ctx in ctxs:
            for seed in seeds:
                runs.append(play(p, spec, bars, ctx, seed))
    vals: dict[str, dict[str, float | None]] = {}
    n_trades: dict[str, int] = {}
    n_dec: dict[str, int] = {}
    for p in personas:
        mine = [r for r in runs if r.persona == p.slug]
        pooled = pool(mine, f"audit-{p.slug}")
        report = build_report(pooled)
        vals[p.slug] = values(report)
        n_trades[p.slug] = report.n_trades
        n_dec[p.slug] = len(pooled.decisions)
    acc, conf = classify(runs)
    return AuditResult(
        personas=personas,
        scenarios=[w[0] for w in windows],
        seeds=list(seeds),
        values=vals,
        n_trades=n_trades,
        n_decisions=n_dec,
        direction=direction_checks(vals) if BENCHMARK in vals else [],
        js=js_matrix(runs),
        accuracy=acc,
        confusion=conf,
        dists=action_dists(runs),
    )
