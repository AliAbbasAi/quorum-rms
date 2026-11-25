"""Systematic lens: S01-S14 (METRICS.md §4).

Per-trade results are in R when every trade has a stop (capability `stops`),
otherwise in quote currency. Observed facts (drawdown, streaks) get zero-width
"CIs" for strength purposes: their uncertainty is sample size, not estimation.
Model outputs (S07 expected streak, S09 risk of ruin) are kind=model_prediction
and state their i.i.d. assumption.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence

import numpy as np
import numpy.typing as npt

from quorum import rules
from quorum.engine.behavioral.features import f09_payoff_asymmetry
from quorum.engine.context import Context
from quorum.engine.evidence import FloatArray, bootstrap_ci, needs_more, strength
from quorum.schemas.canonical import CanonicalTrade
from quorum.schemas.measured import Kind, Measured
from quorum.schemas.report import MetricResult

IID_NOTE = "assumes trades are independent and identically distributed (resampled with replacement)"


def _result(
    sid: str,
    label: str,
    measured: Measured,
    components: dict[str, Measured] | None = None,
    notes: Sequence[str] = (),
) -> MetricResult:
    return MetricResult(
        id=sid,
        label=label,
        lens="systematic",
        measured=measured,
        components=components or {},
        notes=list(notes),
    )


def _missing(
    ctx: Context, sid: str, label: str, unit: str, status: str, reason: str, n: int = 0
) -> MetricResult:
    return _result(sid, label, ctx.factory.missing(status, reason, unit, n_obs=n))  # type: ignore[arg-type]


def per_trade(
    ctx: Context, trades: Sequence[CanonicalTrade] | None = None
) -> tuple[FloatArray, str]:
    ts = list(ctx.trades if trades is None else trades)
    if ctx.has("stops") and all(t.r_multiple is not None for t in ts):
        return np.asarray([float(t.r_multiple or 0.0) for t in ts]), "R per trade"
    return np.asarray([t.net_pnl for t in ts]), f"{ctx.session.account.currency} per trade"


def _observed(
    ctx: Context,
    value: float,
    unit: str,
    n: int,
    min_n: int,
    kind: Kind = "observed_finding",
    refs: Sequence[str] = (),
) -> Measured:
    tier = strength(n, (value, value), min_n)
    if tier == "insufficient":
        return ctx.factory.missing(
            "insufficient_data", needs_more(n, min_n, "trades"), unit, n_obs=n, kind=kind
        )
    return ctx.factory.computed(
        value,
        unit,
        n_obs=n,
        min_n=min_n,
        kind=kind,
        provenance="observed_finding",
        forced_strength=tier,
        refs=refs,
    )


def _mean_ci(ctx: Context, x: FloatArray, unit: str, min_n: int) -> tuple[Measured, FloatArray]:
    """Mean with bootstrap CI; strength judged on a scale normalised by mean |x|."""
    value = float(x.mean())
    low, high, reps = bootstrap_ci(
        [x], lambda a: float(a.mean()), seed=ctx.seed, vectorized=lambda a: a.mean(1)
    )
    scale_ = float(np.mean(np.abs(x))) or 1.0
    tier = strength(x.size, (low / scale_, high / scale_), min_n)
    m = ctx.factory.computed(
        value,
        unit,
        n_obs=int(x.size),
        min_n=min_n,
        ci=(low, high),
        seed=ctx.seed,
        forced_strength=tier if tier != "insufficient" else None,
    )
    return m, reps


# --- S01-S05 -------------------------------------------------------------------


def s01_win_rate(ctx: Context) -> MetricResult:
    wins = sum(t.outcome == "win" for t in ctx.trades)
    losses = sum(t.outcome == "loss" for t in ctx.trades)
    m = ctx.factory.proportion(
        wins, wins + losses, min_n=rules.SYSTEMATIC_MIN_N, noun="wins and losses"
    )
    return _result("S01", "Win rate", m, notes=["scratches excluded"])


def s02_payoff(ctx: Context) -> MetricResult:
    f09 = f09_payoff_asymmetry(ctx)
    return _result(
        "S02",
        "Payoff ratio (average win / average loss)",
        f09.measured,
        notes=["same computation as F09"],
    )


def s03_expectancy(ctx: Context) -> MetricResult:
    sid, label = "S03", "Expectancy (average result per trade)"
    x, unit = per_trade(ctx)
    need = rules.SYSTEMATIC_MIN_N
    if x.size < need:
        return _missing(
            ctx,
            sid,
            label,
            unit,
            "insufficient_data",
            needs_more(int(x.size), need, "trades"),
            int(x.size),
        )
    m, _ = _mean_ci(ctx, x, unit, need)
    comps: dict[str, Measured] = {}
    if unit.startswith("R"):
        q = np.asarray([t.net_pnl for t in ctx.trades])
        comps["expectancy_quote"], _ = _mean_ci(
            ctx, q, f"{ctx.session.account.currency} per trade", need
        )
    return _result(sid, label, m, comps)


def s04_edge_confidence(ctx: Context) -> MetricResult:
    sid, label = "S04", "Is the edge distinguishable from zero?"
    unit = "share of bootstrap samples > 0"
    x, x_unit = per_trade(ctx)
    need = rules.S04_MIN_N
    if x.size < need:
        return _missing(
            ctx,
            sid,
            label,
            unit,
            "insufficient_data",
            needs_more(int(x.size), need, "trades"),
            int(x.size),
        )
    low, high, reps = bootstrap_ci(
        [x], lambda a: float(a.mean()), seed=ctx.seed, vectorized=lambda a: a.mean(1)
    )
    share = float((reps > 0).mean())
    excludes = low > 0 or high < 0
    m = ctx.factory.computed(
        share,
        unit,
        n_obs=int(x.size),
        min_n=need,
        seed=ctx.seed,
        forced_strength=strength(int(x.size), None, need),
    )
    verdict = (
        "the 95% interval of expectancy excludes zero"
        if excludes
        else "the 95% interval of expectancy includes zero: no edge distinguishable yet"
    )
    return _result(sid, label, m, notes=[verdict, f"expectancy measured in {x_unit}"])


def s05_profit_factor(ctx: Context) -> MetricResult:
    sid, label = "S05", "Profit factor (gross profit / gross loss)"
    unit = "ratio"
    pnl = np.asarray([t.net_pnl for t in ctx.trades])
    need = rules.SYSTEMATIC_MIN_N
    if pnl.size < need:
        return _missing(
            ctx,
            sid,
            label,
            unit,
            "insufficient_data",
            needs_more(int(pnl.size), need, "trades"),
            int(pnl.size),
        )
    if not (pnl < 0).any():
        return _missing(
            ctx, sid, label, unit, "not_computable", "no losing trades in the data", int(pnl.size)
        )

    def pf(a: FloatArray) -> float:
        loss = -a[a < 0].sum()
        return float(a[a > 0].sum() / loss) if loss > 0 else float("nan")

    value = pf(pnl)

    def pf_rows(a: FloatArray) -> FloatArray:
        loss = -np.where(a < 0, a, 0.0).sum(1)
        out: FloatArray = np.where(a > 0, a, 0.0).sum(1) / np.where(loss > 0, loss, np.nan)
        return out

    low, high, _ = bootstrap_ci([pnl], pf, seed=ctx.seed, vectorized=pf_rows)
    m = ctx.factory.computed(
        value,
        unit,
        n_obs=int(pnl.size),
        min_n=need,
        ci=(low, high),
        seed=ctx.seed,
        width_mode="relative",
    )
    return _result(sid, label, m)


# --- S06 / S07 -------------------------------------------------------------------


def equity_curve(ctx: Context) -> tuple[FloatArray, list[CanonicalTrade]]:
    by_close = sorted(ctx.trades, key=lambda t: (t.closed_at, t.trade_id))
    start = ctx.session.account.starting_balance or 0.0
    curve = start + np.concatenate([[0.0], np.cumsum([t.net_pnl for t in by_close])])
    return curve, by_close


def s06_max_drawdown(ctx: Context) -> MetricResult:
    sid, label = "S06", "Maximum drawdown (closed trades)"
    cur = ctx.session.account.currency
    need = rules.SYSTEMATIC_MIN_N
    if ctx.n < need:
        return _missing(
            ctx, sid, label, cur, "insufficient_data", needs_more(ctx.n, need, "trades"), ctx.n
        )
    curve, by_close = equity_curve(ctx)
    peaks = np.maximum.accumulate(curve)
    dd_abs = peaks - curve
    k = int(np.argmax(dd_abs))
    trough_ref = [by_close[k - 1].trade_id] if k > 0 else []
    abs_m = _observed(ctx, float(dd_abs.max()), cur, ctx.n, need, refs=trough_ref)
    comps: dict[str, Measured] = {"max_drawdown_abs": abs_m}
    main = abs_m
    if ctx.has("equity"):
        with np.errstate(divide="ignore", invalid="ignore"):
            pct = np.where(peaks > 0, dd_abs / peaks, 0.0)
        main = _observed(ctx, float(100 * pct.max()), "% from peak", ctx.n, need, refs=trough_ref)
        comps["max_drawdown_pct"] = main
    return _result(
        sid,
        label,
        main,
        comps,
        ["closed-trade equity only: intraday drawdown is not visible in a CSV"],
    )


def _max_run(flags: Sequence[bool] | Sequence[float]) -> int:
    best = run = 0
    for f in flags:
        run = run + 1 if f else 0
        best = max(best, run)
    return best


def _max_run_rows(flags: npt.NDArray[np.bool_]) -> npt.NDArray[np.int64]:
    """Longest run of True per row of a (b, n) boolean matrix."""
    c = np.cumsum(flags, axis=1)
    reset = np.maximum.accumulate(np.where(~flags, c, 0), axis=1)
    out: npt.NDArray[np.int64] = (c - reset).max(axis=1)
    return out


def s07_losing_streak(ctx: Context) -> MetricResult:
    sid, label = "S07", "Longest losing streak"
    decided = [t for t in ctx.trades if t.outcome != "scratch"]
    need = rules.SYSTEMATIC_MIN_N
    if len(decided) < need:
        return _missing(
            ctx,
            sid,
            label,
            "trades",
            "insufficient_data",
            needs_more(len(decided), need, "wins and losses"),
            len(decided),
        )
    flags = np.asarray([t.outcome == "loss" for t in decided])
    observed = _max_run(flags.tolist())
    rng = np.random.default_rng(ctx.seed)
    shuffled = rng.permuted(np.tile(flags, (rules.S07_SHUFFLES, 1)), axis=1)
    sims = _max_run_rows(shuffled.astype(bool))
    obs_m = _observed(ctx, float(observed), "trades", len(decided), need)
    comps = {
        "expected_max_if_random_order": ctx.factory.computed(
            float(sims.mean()),
            "trades",
            kind="model_prediction",
            n_obs=len(decided),
            min_n=need,
            seed=ctx.seed,
            ci=(float(np.quantile(sims, 0.025)), float(np.quantile(sims, 0.975))),
            width_mode="relative",
        ),
        "share_of_shuffles_at_least_observed": ctx.factory.computed(
            float((sims >= observed).mean()),
            "share",
            kind="model_prediction",
            n_obs=len(decided),
            min_n=need,
            seed=ctx.seed,
            forced_strength=strength(len(decided), None, need),
        ),
    }
    return _result(
        sid,
        label,
        obs_m,
        comps,
        ["expected streak comes from shuffling your own outcomes (seeded)"],
    )


# --- S08 / S09 -------------------------------------------------------------------


def s08_risk_per_trade(ctx: Context) -> MetricResult:
    sid, label = "S08", "Risk per trade (% of equity)"
    unit = "% of equity"
    if not (ctx.has("stops") and ctx.has("equity")):
        return _missing(
            ctx, sid, label, unit, "not_computable", "needs stop prices and a starting balance"
        )
    risk = np.asarray(
        [
            100 * t.risk_amount / eq
            for t, eq in zip(ctx.trades, ctx.equity_at_open, strict=True)
            if t.risk_amount is not None and eq is not None and eq > 0
        ]
    )
    need = rules.SYSTEMATIC_MIN_N
    if risk.size < need:
        return _missing(
            ctx,
            sid,
            label,
            unit,
            "insufficient_data",
            needs_more(int(risk.size), need, "trades with stops"),
            int(risk.size),
        )
    med = float(np.median(risk))
    low, high, _ = bootstrap_ci(
        [risk], lambda a: float(np.median(a)), seed=ctx.seed, vectorized=lambda a: np.median(a, 1)
    )
    m = ctx.factory.computed(
        med,
        unit,
        n_obs=int(risk.size),
        min_n=need,
        ci=(low, high),
        seed=ctx.seed,
        width_mode="relative",
    )
    comps = {
        "p90": _observed(ctx, float(np.percentile(risk, 90)), unit, int(risk.size), need, "metric"),
        "max": _observed(ctx, float(risk.max()), unit, int(risk.size), need, "metric"),
    }
    return _result(sid, label, m, comps, ["median shown; risk = |entry - stop| x quantity"])


def s09_risk_of_ruin(ctx: Context) -> MetricResult:
    sid, label = "S09", "Risk of ruin (simulated)"
    unit = "probability"
    if not ctx.has("equity"):
        return _missing(ctx, sid, label, unit, "not_computable", "needs a starting balance")
    rets = np.asarray(
        [
            t.net_pnl / eq
            for t, eq in zip(ctx.trades, ctx.equity_at_open, strict=True)
            if eq is not None and eq > 0
        ]
    )
    need = rules.S04_MIN_N
    if rets.size < need:
        return _missing(
            ctx,
            sid,
            label,
            unit,
            "insufficient_data",
            needs_more(int(rets.size), need, "trades"),
            int(rets.size),
        )
    rng = np.random.default_rng(ctx.seed)
    draws = rng.choice(rets, size=(rules.S09_PATHS, rules.S09_HORIZON), replace=True)
    paths = np.cumprod(1.0 + draws, axis=1)
    ruined = (paths <= 1.0 - rules.S09_RUIN_FRAC).any(axis=1)
    p = float(ruined.mean())
    m = ctx.factory.computed(
        p,
        unit,
        kind="model_prediction",
        n_obs=int(rets.size),
        min_n=need,
        seed=ctx.seed,
        forced_strength=strength(int(rets.size), None, need),
    )
    note = (
        f"P(equity falls {rules.S09_RUIN_FRAC:.0%} below its current level within the next "
        f"{rules.S09_HORIZON} trades), {rules.S09_PATHS:,} seeded paths"
    )
    return _result(sid, label, m, notes=[note, IID_NOTE])


# --- S10 / S11 -------------------------------------------------------------------


def s10_expectancy_stability(ctx: Context) -> MetricResult:
    sid, label = "S10", "Stability of expectancy over time"
    by_close = sorted(ctx.trades, key=lambda t: (t.closed_at, t.trade_id))
    x, unit = per_trade(ctx, by_close)
    need = rules.S10_MIN_N
    if x.size < need:
        return _missing(
            ctx,
            sid,
            label,
            f"{unit} per trade",
            "insufficient_data",
            needs_more(int(x.size), need, "trades"),
            int(x.size),
        )
    w = rules.S10_WINDOW
    rolling = np.convolve(x, np.ones(w) / w, mode="valid")
    signs = np.sign(rolling)
    nonzero = signs[signs != 0]
    flips = int((nonzero[1:] != nonzero[:-1]).sum()) if nonzero.size > 1 else 0
    idx = np.arange(rolling.size, dtype=float)
    slope = float(np.polyfit(idx, rolling, 1)[0])
    m = _observed(
        ctx,
        slope,
        f"change in rolling-{w} expectancy ({unit}) per trade",
        int(x.size),
        need,
        kind="metric",
    )
    comps = {
        "sign_flips": _observed(ctx, float(flips), "count", int(x.size), need),
        "share_positive_windows": _observed(
            ctx, float((rolling > 0).mean()), "share", int(x.size), need, kind="metric"
        ),
    }
    return _result(sid, label, m, comps, [f"rolling window = {w} trades"])


def s11_model_consistency(ctx: Context) -> MetricResult:
    sid, label = "S11", "Model consistency (repeatable setups)"
    unit = "concentration 0-1"
    if not ctx.has("setup_tags"):
        return _missing(
            ctx,
            sid,
            label,
            unit,
            "not_computable",
            "no repeatable model is visible in the data (setup tags missing)",
        )
    tagged = [t for t in ctx.trades if t.setup_tag]
    counts = Counter(t.setup_tag or "" for t in tagged)
    k = len(counts)
    probs = np.asarray(list(counts.values()), dtype=float) / len(tagged)
    conc = 1.0 if k == 1 else float(1 + (probs * np.log(probs)).sum() / math.log(k))
    need = rules.SYSTEMATIC_MIN_N
    m = _observed(ctx, conc, unit, len(tagged), need, kind="metric")
    comps: dict[str, Measured] = {
        "tagged_share": ctx.factory.proportion(len(tagged), ctx.n, min_n=need, noun="trades")
    }
    for tag in sorted(counts):
        group = [t for t in tagged if t.setup_tag == tag]
        x, u = per_trade(ctx, group)
        if x.size >= rules.SEGMENT_MIN_N:
            comps[f"setup:{tag}"], _ = _mean_ci(ctx, x, u, rules.SEGMENT_MIN_N)
        else:
            comps[f"setup:{tag}"] = ctx.factory.missing(
                "insufficient_data",
                needs_more(int(x.size), rules.SEGMENT_MIN_N, "trades"),
                u,
                n_obs=int(x.size),
            )
    return _result(sid, label, m, comps, ["1 = one setup only; 0 = trades spread evenly"])


# --- S12 -------------------------------------------------------------------------


def s12_exposure(ctx: Context) -> MetricResult:
    sid, label = "S12", "Exposure profile"
    need = rules.SYSTEMATIC_MIN_N
    cur = ctx.session.account.currency
    if ctx.n < need:
        return _missing(
            ctx, sid, label, cur, "insufficient_data", needs_more(ctx.n, need, "trades"), ctx.n
        )
    if not ctx.timing_ok:
        return _missing(
            ctx,
            sid,
            label,
            cur,
            "not_computable",
            "export has no open/close times, so overlapping positions cannot be identified",
        )
    events: list[tuple[object, int, float, int]] = []
    for i, t in enumerate(ctx.trades):
        events.append((t.opened_at, 1, t.notional, i))
        events.append((t.closed_at, 0, -t.notional, i))
    events.sort(key=lambda e: (e[0], e[1]))  # closes before opens at the same instant
    running, best, best_ratio = 0.0, 0.0, 0.0
    for _, is_open, delta, i in events:
        running += delta
        best = max(best, running)
        eq = ctx.equity_at_open[i]
        if is_open and eq is not None and eq > 0:
            best_ratio = max(best_ratio, running / eq)
    comps: dict[str, Measured] = {
        "max_concurrent_notional": _observed(ctx, best, cur, ctx.n, need, kind="metric")
    }
    main = comps["max_concurrent_notional"]
    if ctx.has("equity"):
        main = _observed(ctx, best_ratio, "x equity", ctx.n, need, kind="metric")
        comps["max_concurrent_notional_over_equity"] = main
    lev = [t.leverage for t in ctx.trades if t.leverage is not None]
    if len(lev) >= need:
        comps["median_leverage"] = _observed(
            ctx, float(np.median(lev)), "x", len(lev), need, kind="metric"
        )
    else:
        comps["median_leverage"] = ctx.factory.missing(
            "not_computable", "leverage is not reported in this export", "x"
        )
    return _result(sid, label, main, comps)


# --- S13 / S14 -------------------------------------------------------------------


def _segments(
    ctx: Context, groups: dict[str, list[CanonicalTrade]], prefix: str
) -> dict[str, Measured]:
    out: dict[str, Measured] = {}
    for key in groups:
        x, unit = per_trade(ctx, groups[key])
        if x.size >= rules.SEGMENT_MIN_N:
            out[f"{prefix}:{key}"], _ = _mean_ci(ctx, x, unit, rules.SEGMENT_MIN_N)
        else:
            out[f"{prefix}:{key}"] = ctx.factory.missing(
                "insufficient_data",
                needs_more(int(x.size), rules.SEGMENT_MIN_N, "trades"),
                unit,
                n_obs=int(x.size),
            )
    return out


def _hold_bucket(minutes: float) -> str:
    edges = rules.S13_HOLD_BUCKETS_MIN
    labels = ["<5m", "5m-1h", "1h-4h", "4h-1d", ">1d"]
    for edge, lab in zip(edges, labels, strict=False):
        if minutes < edge:
            return lab
    return labels[-1]


def s13_time_segmentation(ctx: Context) -> MetricResult:
    sid, label = "S13", "Expectancy by session, weekday and holding time"
    if not ctx.clock_ok:
        return _missing(
            ctx,
            sid,
            label,
            "per trade",
            "not_computable",
            "export has no timestamps, so sessions, weekdays and holding times are unknown",
        )
    sessions: dict[str, list[CanonicalTrade]] = defaultdict(list)
    weekdays: dict[str, list[CanonicalTrade]] = defaultdict(list)
    holds: dict[str, list[CanonicalTrade]] = defaultdict(list)
    for t in ctx.trades:
        h = t.opened_at.hour
        for name, (a, b) in rules.S13_SESSIONS.items():
            if a <= h < b:
                sessions[name].append(t)
        weekdays[t.opened_at.strftime("%a")].append(t)
        if ctx.timing_ok:
            holds[_hold_bucket(t.hold_seconds / 60)].append(t)
    comps = {
        **_segments(ctx, dict(sessions), "session"),
        **_segments(ctx, dict(weekdays), "weekday"),
        **_segments(ctx, dict(holds), "hold"),
    }
    computed = {k: m for k, m in comps.items() if k.startswith("session:") and m.value is not None}
    _, unit = per_trade(ctx)
    if len(computed) < 2:
        main = ctx.factory.missing(
            "insufficient_data", "needs at least two sessions with enough trades", unit
        )
    else:
        vals = [m.value for m in computed.values() if m.value is not None]
        main = _observed(
            ctx,
            max(vals) - min(vals),
            f"{unit} (best - worst session)",
            min(m.n_obs for m in computed.values()),
            rules.SEGMENT_MIN_N,
            kind="metric",
        )
    notes = [
        "many segments are compared: some differences will appear by chance (multiple comparisons)",
        "sessions in UTC: Asia 00-08, London 07-16, NY 13-22",
    ]
    if not ctx.timing_ok:
        notes.append("holding-time buckets unavailable: no opening times in export")
    return _result(sid, label, main, comps, notes)


def s14_symbol_concentration(ctx: Context) -> MetricResult:
    sid, label = "S14", "Symbol concentration"
    unit = "share of absolute PnL"
    need = rules.SYSTEMATIC_MIN_N
    if ctx.n < need:
        return _missing(
            ctx, sid, label, unit, "insufficient_data", needs_more(ctx.n, need, "trades"), ctx.n
        )
    groups: dict[str, list[CanonicalTrade]] = defaultdict(list)
    for t in ctx.trades:
        groups[t.symbol].append(t)
    abs_pnl = {s: sum(abs(t.net_pnl) for t in ts) for s, ts in groups.items()}
    total = sum(abs_pnl.values())
    if total <= 0:
        return _missing(ctx, sid, label, unit, "not_computable", "all trades have zero PnL")
    top = max(abs_pnl, key=abs_pnl.__getitem__)
    m = _observed(
        ctx, abs_pnl[top] / total, unit, ctx.n, need, kind="metric", refs=[f"symbol:{top}"]
    )
    comps = _segments(ctx, dict(groups), "symbol")
    for s in sorted(groups):
        comps[f"pnl_share:{s}"] = _observed(
            ctx, abs_pnl[s] / total, unit, len(groups[s]), 1, kind="metric"
        )
    return _result(sid, label, m, comps, [f"largest share: {top}"])


METRICS: tuple[Callable[[Context], MetricResult], ...] = (
    s01_win_rate,
    s02_payoff,
    s03_expectancy,
    s04_edge_confidence,
    s05_profit_factor,
    s06_max_drawdown,
    s07_losing_streak,
    s08_risk_per_trade,
    s09_risk_of_ruin,
    s10_expectancy_stability,
    s11_model_consistency,
    s12_exposure,
    s13_time_segmentation,
    s14_symbol_concentration,
)


def compute_systematic(ctx: Context) -> list[MetricResult]:
    return [m(ctx) for m in METRICS]
