"""Journal-computable behavioral features: F01-F12, F15, F18 (METRICS.md §2).

Each function takes a Context and returns a MetricResult whose `measured`
holds the headline value. Features degrade to insufficient_data (too few
eligible events) or not_computable (data lacks a required capability), with
the reason stated. Labels describe behavior, never emotions.
"""

from __future__ import annotations

import itertools
import math
import statistics
from collections import Counter
from collections.abc import Callable, Sequence

import numpy as np
import pandas as pd

from quorum import rules
from quorum.engine.context import Context
from quorum.engine.evidence import FloatArray, bootstrap_ci, needs_more
from quorum.schemas.canonical import CanonicalTrade, side_sign
from quorum.schemas.measured import Measured
from quorum.schemas.report import MetricResult

NO_TIMING = "export has no opening times, so timing between trades cannot be measured"
NO_CLOCK = "export has no timestamps, so days and sessions cannot be identified"
F10_SLIPPAGE_ALLOWANCE = 1.10  # D-016: exit counts as beyond the stop if >10% past it


def _result(
    fid: str,
    label: str,
    measured: Measured,
    components: dict[str, Measured] | None = None,
    notes: Sequence[str] = (),
) -> MetricResult:
    return MetricResult(
        id=fid,
        label=label,
        lens="behavioral",
        measured=measured,
        components=components or {},
        notes=list(notes),
    )


def _unavailable(ctx: Context, fid: str, label: str, unit: str, reason: str) -> MetricResult:
    return _result(fid, label, ctx.factory.missing("not_computable", reason, unit))


def _too_few(ctx: Context, fid: str, label: str, unit: str, reason: str, n: int) -> MetricResult:
    return _result(fid, label, ctx.factory.missing("insufficient_data", reason, unit, n_obs=n))


def _mean(a: FloatArray) -> float:
    return float(np.mean(a))


def _shortfall(groups: Sequence[tuple[int, int, str]]) -> str | None:
    """groups: (have, need, noun). Returns a combined reason or None if all satisfied."""
    parts = [needs_more(h, n, noun) for h, n, noun in groups if h < n]
    return "; ".join(parts) if parts else None


def _diff_of_shares(
    ctx: Context,
    fid: str,
    label: str,
    a: list[bool],
    b: list[bool],
    min_a: int,
    min_b: int,
    noun_a: str,
    noun_b: str,
    refs: list[str],
    extra: dict[str, Measured] | None = None,
) -> MetricResult:
    unit = "difference of shares"
    reason = _shortfall([(len(a), min_a, noun_a), (len(b), min_b, noun_b)])
    if reason:
        return _too_few(ctx, fid, label, unit, reason, min(len(a), len(b)))
    fa, fb = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    value = float(fa.mean() - fb.mean())
    low, high, _ = bootstrap_ci(
        [fa, fb],
        lambda x, y: _mean(x) - _mean(y),
        seed=ctx.seed,
        vectorized=lambda x, y: x.mean(1) - y.mean(1),
    )
    n = min(len(a), len(b))
    measured = ctx.factory.computed(
        value, unit, n_obs=n, min_n=min(min_a, min_b), ci=(low, high), seed=ctx.seed, refs=refs
    )
    comps = {
        f"after_{noun_a}": ctx.factory.proportion(sum(a), len(a), min_n=min_a, noun=noun_a),
        f"after_{noun_b}": ctx.factory.proportion(sum(b), len(b), min_n=min_b, noun=noun_b),
        **(extra or {}),
    }
    return _result(fid, label, measured, comps, [f"n = smaller group ({n})"])


def _stat_ci(
    ctx: Context,
    samples: Sequence[FloatArray],
    stat: Callable[..., float],
    value: float,
    unit: str,
    n: int,
    min_n: int,
    refs: Sequence[str] = (),
    relative: bool = False,
    vec: Callable[..., FloatArray] | None = None,
) -> Measured:
    low, high, _ = bootstrap_ci(samples, stat, seed=ctx.seed, vectorized=vec)
    return ctx.factory.computed(
        value,
        unit,
        n_obs=n,
        min_n=min_n,
        ci=(low, high),
        seed=ctx.seed,
        width_mode="relative" if relative else "absolute",
        refs=refs,
    )


def _tau_component(ctx: Context) -> Measured:
    return ctx.factory.computed(
        ctx.tau_min,
        "minutes",
        n_obs=ctx.tau_n,
        forced_strength="weak",  # a window parameter, not an estimate with a CI
    )


# --- F01 ------------------------------------------------------------------------


def f01_post_loss_reentry(ctx: Context) -> MetricResult:
    fid, label = "F01", "Fast re-entry after losses vs after wins"
    if not ctx.timing_ok:
        return _unavailable(ctx, fid, label, "difference of shares", NO_TIMING)
    after_loss, after_win, refs = [], [], []
    for i, t in enumerate(ctx.trades):
        lat = ctx.latency_min[i]
        if lat is None or t.outcome == "scratch":
            continue
        fast = lat <= ctx.tau_min
        if t.outcome == "loss":
            after_loss.append(fast)
            if fast:
                nxt = ctx.next_entry[i]
                assert nxt is not None
                refs.append(ctx.trades[nxt].trade_id)
        else:
            after_win.append(fast)
    lo, wi = rules.MIN_N[fid]
    return _diff_of_shares(
        ctx,
        fid,
        label,
        after_loss,
        after_win,
        lo,
        wi,
        "losses",
        "wins",
        refs,
        {"tau_minutes": _tau_component(ctx)},
    )


# --- F02 ------------------------------------------------------------------------


def f02_post_loss_size_step_up(ctx: Context) -> MetricResult:
    fid, label = "F02", "Size step-up on the entry after a loss vs after a win"
    after_loss, after_win, refs = [], [], []
    for i, t in enumerate(ctx.trades):
        j = ctx.next_entry[i]
        if j is None or t.outcome == "scratch":
            continue
        base = ctx.baseline[j]
        if base is None:
            continue
        up = ctx.trades[j].notional >= rules.F02_STEP_UP * base
        if t.outcome == "loss":
            after_loss.append(up)
            if up:
                refs.append(ctx.trades[j].trade_id)
        else:
            after_win.append(up)
    lo, wi = rules.MIN_N[fid]
    return _diff_of_shares(ctx, fid, label, after_loss, after_win, lo, wi, "losses", "wins", refs)


# --- F03 ------------------------------------------------------------------------


def f03_same_direction_reentry(ctx: Context) -> MetricResult:
    fid, label = "F03", "Fast same-symbol, same-direction re-entry after losses"
    if not ctx.timing_ok:
        return _unavailable(ctx, fid, label, "share", NO_TIMING)
    flags, refs = [], []
    for i, t in enumerate(ctx.trades):
        j, lat = ctx.next_entry[i], ctx.latency_min[i]
        if t.outcome != "loss" or j is None or lat is None:
            continue
        nxt = ctx.trades[j]
        hit = lat <= ctx.tau_min and nxt.symbol == t.symbol and nxt.side == t.side
        flags.append(hit)
        if hit:
            refs.append(nxt.trade_id)
    m = ctx.factory.proportion(
        sum(flags), len(flags), min_n=rules.MIN_N[fid][0], noun="losses", refs=refs
    )
    return _result(fid, label, m, {"tau_minutes": _tau_component(ctx)})


# --- F04 / F05 -------------------------------------------------------------------


def _decided(ctx: Context) -> list[CanonicalTrade]:
    return [t for t in ctx.trades if t.outcome != "scratch"]


def f04_loss_streak_escalation(ctx: Context) -> MetricResult:
    fid, label = "F04", "Size escalation within losing streaks"
    streaks: list[list[CanonicalTrade]] = []
    current: list[CanonicalTrade] = []
    for t in _decided(ctx):
        if t.outcome == "loss":
            current.append(t)
        else:
            if len(current) >= 2:
                streaks.append(current)
            current = []
    if len(current) >= 2:
        streaks.append(current)
    flags = [s[-1].notional >= rules.F04_ESCALATION * s[0].notional for s in streaks]
    refs = [s[-1].trade_id for s, f in zip(streaks, flags, strict=True) if f]
    m = ctx.factory.proportion(
        sum(flags), len(flags), min_n=rules.MIN_N[fid][0], noun="losing streaks of 2+", refs=refs
    )
    return _result(fid, label, m)


def _spearman(x: FloatArray, y: FloatArray) -> float:
    rx = pd.Series(x).rank().to_numpy()
    ry = pd.Series(y).rank().to_numpy()
    if np.std(rx) == 0 or np.std(ry) == 0:
        return float("nan")
    return float(np.corrcoef(rx, ry)[0, 1])


def _spearman_rows(x: FloatArray, y: FloatArray) -> FloatArray:
    """Row-wise Spearman rho for (b, n) arrays, average ranks for ties."""
    rx = pd.DataFrame(x).rank(axis=1).to_numpy()
    ry = pd.DataFrame(y).rank(axis=1).to_numpy()
    rx = rx - rx.mean(1, keepdims=True)
    ry = ry - ry.mean(1, keepdims=True)
    denom = np.sqrt((rx * rx).sum(1) * (ry * ry).sum(1))
    out: FloatArray = np.where(denom > 0, (rx * ry).sum(1) / np.where(denom > 0, denom, 1), np.nan)
    return out


def f05_streak_size_sensitivity(ctx: Context) -> MetricResult:
    fid, label = "F05", "Link between win/loss streak and next position size"
    unit = "spearman rho"
    decided = _decided(ctx)
    xs: list[float] = []
    ys: list[float] = []
    streak = 0
    for prev, cur in itertools.pairwise(decided):
        if prev.outcome == "win":
            streak = streak + 1 if streak > 0 else 1
        else:
            streak = streak - 1 if streak < 0 else -1
        xs.append(float(streak))
        ys.append(math.log(cur.notional / prev.notional))
    need = rules.MIN_N[fid][0]
    if len(xs) < need:
        return _too_few(ctx, fid, label, unit, needs_more(len(xs), need, "trade pairs"), len(xs))
    x, y = np.asarray(xs), np.asarray(ys)
    rho = _spearman(x, y)
    if not math.isfinite(rho):
        return _unavailable(ctx, fid, label, unit, "position size or streak never varies")
    idx = np.arange(len(xs), dtype=float)

    def stat(i: FloatArray) -> float:
        k = i.astype(int)
        return _spearman(x[k], y[k])

    def vec(i: FloatArray) -> FloatArray:
        k = i.astype(int)
        return _spearman_rows(x[k], y[k])

    m = _stat_ci(ctx, [idx], stat, rho, unit, len(xs), need, vec=vec)
    return _result(fid, label, m, notes=["negative = larger size after losing streaks"])


# --- F06 ------------------------------------------------------------------------


def f06_activity_burstiness(ctx: Context) -> MetricResult:
    fid, label = "F06", "Share of days with a burst of trading activity"
    if not ctx.clock_ok:
        return _unavailable(ctx, fid, label, "share", NO_CLOCK)
    counts = Counter(t.opened_at.date() for t in ctx.trades)
    days = sorted(counts)
    need = rules.MIN_N[fid][0]
    if len(days) < need:
        return _too_few(
            ctx, fid, label, "share", needs_more(len(days), need, "trading days"), len(days)
        )
    med = statistics.median(counts.values())
    burst = [d for d in days if counts[d] >= rules.F06_BURST_MULT * med]
    m = ctx.factory.proportion(
        len(burst),
        len(days),
        min_n=need,
        noun="trading days",
        refs=[f"day:{d.isoformat()}" for d in burst],
    )
    median_m = ctx.factory.computed(
        float(med), "trades per day", n_obs=len(days), min_n=need, forced_strength="weak"
    )
    return _result(fid, label, m, {"median_trades_per_day": median_m})


# --- F07 ------------------------------------------------------------------------


def f07_fee_drag(ctx: Context) -> MetricResult:
    fid, label = "F07", "Fees as a share of gross profit"
    unit = "fees / gross profit"
    if not ctx.has("fees"):
        return _unavailable(ctx, fid, label, unit, "fees are not reported for most trades")
    rows = [t for t in ctx.trades if t.fees is not None]
    need = rules.MIN_N[fid][0]
    if len(rows) < need:
        return _too_few(
            ctx, fid, label, unit, needs_more(len(rows), need, "trades with fees"), len(rows)
        )
    fees = np.asarray([t.fees or 0.0 for t in rows])
    gross = np.asarray([max(t.gross_pnl, 0.0) for t in rows])
    if gross.sum() <= 0:
        return _unavailable(ctx, fid, label, unit, "no gross profit to compare fees against")

    def stat(f: FloatArray, g: FloatArray) -> float:
        return float(f.sum() / g.sum()) if g.sum() > 0 else float("nan")

    value = float(fees.sum() / gross.sum())
    idx = np.arange(len(rows), dtype=float)
    m = _stat_ci(
        ctx,
        [idx],
        lambda i: stat(fees[i.astype(int)], gross[i.astype(int)]),
        value,
        unit,
        len(rows),
        need,
        vec=lambda i: fees[i.astype(int)].sum(1) / gross[i.astype(int)].sum(1),
    )
    return _result(fid, label, m)


# --- F08 / F09 ------------------------------------------------------------------


def f08_hold_time_asymmetry(ctx: Context) -> MetricResult:
    fid, label = "F08", "Median holding time of losers vs winners"
    unit = "ratio"
    if not ctx.timing_ok:
        return _unavailable(ctx, fid, label, unit, NO_TIMING)
    losers = np.asarray([t.hold_seconds / 60 for t in ctx.trades if t.outcome == "loss"])
    winners = np.asarray([t.hold_seconds / 60 for t in ctx.trades if t.outcome == "win"])
    lo, wi = rules.MIN_N[fid]
    reason = _shortfall([(len(losers), lo, "losing trades"), (len(winners), wi, "winning trades")])
    if reason:
        return _too_few(ctx, fid, label, unit, reason, min(len(losers), len(winners)))
    med_w = float(np.median(winners))
    if med_w <= 0:
        return _unavailable(ctx, fid, label, unit, "winning trades have zero holding time")

    def stat(a: FloatArray, b: FloatArray) -> float:
        mb = float(np.median(b))
        return float(np.median(a)) / mb if mb > 0 else float("nan")

    value = float(np.median(losers)) / med_w
    m = _stat_ci(
        ctx,
        [losers, winners],
        stat,
        value,
        unit,
        min(len(losers), len(winners)),
        min(lo, wi),
        vec=lambda a, b: np.median(a, 1) / np.median(b, 1),
        relative=True,
    )
    comps = {
        "median_loser_hold_min": ctx.factory.computed(
            float(np.median(losers)), "minutes", n_obs=len(losers), forced_strength="weak"
        ),
        "median_winner_hold_min": ctx.factory.computed(
            med_w, "minutes", n_obs=len(winners), forced_strength="weak"
        ),
    }
    return _result(fid, label, m, comps, [">1 = losers held longer than winners"])


def _uses_r(ctx: Context, trades: Sequence[CanonicalTrade]) -> bool:
    return ctx.has("stops") and all(t.r_multiple is not None for t in trades)


def payoff_arrays(ctx: Context) -> tuple[FloatArray, FloatArray, str]:
    """(win sizes, |loss| sizes, unit) in R when stops exist, else % of notional."""
    decided = _decided(ctx)
    if _uses_r(ctx, decided):
        vals = [(t.outcome, float(t.r_multiple or 0.0)) for t in decided]
        unit = "ratio (R)"
    else:
        vals = [(t.outcome, 100.0 * t.net_pnl / t.notional) for t in decided]
        unit = "ratio (% of notional)"
    wins = np.asarray([v for o, v in vals if o == "win"])
    losses = np.asarray([abs(v) for o, v in vals if o == "loss"])
    return wins, losses, unit


def f09_payoff_asymmetry(ctx: Context) -> MetricResult:
    fid, label = "F09", "Average win size vs average loss size"
    wins, losses, unit = payoff_arrays(ctx)
    wi, lo = rules.MIN_N[fid]
    reason = _shortfall([(len(wins), wi, "winning trades"), (len(losses), lo, "losing trades")])
    if reason:
        return _too_few(ctx, fid, label, unit, reason, min(len(wins), len(losses)))
    if losses.mean() <= 0:
        return _unavailable(ctx, fid, label, unit, "losses have zero size")

    def stat(a: FloatArray, b: FloatArray) -> float:
        return _mean(a) / _mean(b) if _mean(b) > 0 else float("nan")

    value = _mean(wins) / _mean(losses)
    m = _stat_ci(
        ctx,
        [wins, losses],
        stat,
        value,
        unit,
        min(len(wins), len(losses)),
        min(wi, lo),
        vec=lambda a, b: a.mean(1) / b.mean(1),
        relative=True,
    )
    return _result(fid, label, m)


# --- F10 ------------------------------------------------------------------------


def _beyond_stop(t: CanonicalTrade) -> bool | None:
    if t.stop_price is None:
        return None
    s = side_sign(t.side)
    stop_dist = s * (t.entry_price - t.stop_price)
    if stop_dist <= 0:  # stop at/through entry (e.g. trailed into profit)
        return False
    loss_dist = s * (t.entry_price - t.exit_price)
    return loss_dist > F10_SLIPPAGE_ALLOWANCE * stop_dist


def f10_stop_discipline(ctx: Context) -> MetricResult:
    fid, label = "F10", "Losses closed beyond the planned stop"
    if not ctx.has("stops"):
        return _unavailable(
            ctx, fid, label, "share", "stop prices are not reported for most trades"
        )
    need = rules.MIN_N[fid][0]
    usage = ctx.factory.proportion(
        sum(t.stop_price is not None for t in ctx.trades), ctx.n, min_n=need, noun="trades"
    )
    losses = [t for t in ctx.trades if t.outcome == "loss" and t.stop_price is not None]
    flags = [bool(_beyond_stop(t)) for t in losses]
    refs = [t.trade_id for t, f in zip(losses, flags, strict=True) if f]
    beyond = ctx.factory.proportion(
        sum(flags), len(flags), min_n=need, noun="losing trades with a stop", refs=refs
    )
    no_stop = ctx.factory.proportion(
        sum(t.stop_price is None for t in ctx.trades), ctx.n, min_n=need, noun="trades"
    )
    return _result(
        fid,
        label,
        beyond,
        {"stop_usage_rate": usage, "beyond_stop": beyond, "no_stop": no_stop},
        [f"beyond = exit more than {F10_SLIPPAGE_ALLOWANCE - 1:.0%} past the stop distance"],
    )


# --- F11 ------------------------------------------------------------------------


def _cv(a: FloatArray) -> float:
    m = float(np.mean(a))
    return float(np.std(a, ddof=1) / m) if m > 0 and a.size > 1 else float("nan")


def _cv_rows(a: FloatArray) -> FloatArray:
    m = a.mean(1)
    out: FloatArray = np.where(m > 0, a.std(1, ddof=1) / np.where(m > 0, m, 1), np.nan)
    return out


def f11_sizing_instability(ctx: Context) -> MetricResult:
    fid, label = "F11", "Variation in position size"
    unit = "coefficient of variation"
    need = rules.MIN_N[fid][0]
    if ctx.n < need:
        return _too_few(ctx, fid, label, unit, needs_more(ctx.n, need, "trades"), ctx.n)
    notional = np.asarray([t.notional for t in ctx.trades])
    m = _stat_ci(ctx, [notional], _cv, _cv(notional), unit, ctx.n, need, vec=_cv_rows)
    comps: dict[str, Measured] = {}
    risk_pct = [
        t.risk_amount / eq
        for t, eq in zip(ctx.trades, ctx.equity_at_open, strict=True)
        if t.risk_amount is not None and eq is not None and eq > 0
    ]
    if ctx.has("stops") and ctx.has("equity") and len(risk_pct) >= need:
        r = np.asarray(risk_pct)
        comps["risk_pct_cv"] = _stat_ci(ctx, [r], _cv, _cv(r), unit, len(r), need, vec=_cv_rows)
    else:
        comps["risk_pct_cv"] = ctx.factory.missing(
            "not_computable", "needs stop prices and a starting balance", unit
        )
    return _result(fid, label, m, comps)


# --- F12 ------------------------------------------------------------------------


def f12_averaging_down(ctx: Context) -> MetricResult:
    fid, label = "F12", "Adds to positions made while underwater"
    if not ctx.has("scale_ins"):
        return _unavailable(ctx, fid, label, "share", "scale-in (add) data is not in this export")
    rows = [t for t in ctx.trades if t.adds_count is not None and t.adds_underwater is not None]
    adds = sum(t.adds_count or 0 for t in rows)
    under = sum(t.adds_underwater or 0 for t in rows)
    refs = [t.trade_id for t in rows if (t.adds_underwater or 0) > 0]
    m = ctx.factory.proportion(under, adds, min_n=rules.MIN_N[fid][0], noun="adds", refs=refs)
    return _result(fid, label, m)


# --- F15 ------------------------------------------------------------------------


def f15_selectivity(ctx: Context) -> MetricResult:
    fid, label = "F15", "Typical time between entries"
    unit = "minutes"
    if not ctx.timing_ok:
        return _unavailable(ctx, fid, label, unit, NO_TIMING)
    opens = [t.opened_at for t in ctx.trades]
    gaps = np.asarray([(b - a).total_seconds() / 60 for a, b in itertools.pairwise(opens)])
    need = rules.MIN_N[fid][0]
    if gaps.size < need:
        return _too_few(
            ctx, fid, label, unit, needs_more(gaps.size, need, "entry intervals"), int(gaps.size)
        )
    med = float(np.median(gaps))
    m = _stat_ci(
        ctx,
        [gaps],
        lambda g: float(np.median(g)),
        med,
        unit,
        int(gaps.size),
        need,
        relative=True,
        vec=lambda g: np.median(g, 1),
    )
    q1, q3 = np.percentile(gaps, [25, 75])
    comps: dict[str, Measured] = {}
    if med > 0:
        comps["dispersion_iqr_over_median"] = ctx.factory.computed(
            float((q3 - q1) / med),
            "ratio",
            n_obs=int(gaps.size),
            min_n=need,
            forced_strength="weak",
        )
    return _result(
        fid,
        label,
        m,
        comps,
        ["journal variant (minutes); the patience index uses the simulator variant"],
    )


# --- F18 ------------------------------------------------------------------------


def f18_post_drawdown_size(ctx: Context) -> MetricResult:
    fid, label = "F18", "Position size while in drawdown vs usual size"
    unit = "ratio to baseline size"
    if not ctx.has("equity"):
        return _unavailable(ctx, fid, label, unit, "needs a starting balance to measure drawdown")
    ratios, refs = [], []
    for t, dd, base in zip(ctx.trades, ctx.drawdown_at_open, ctx.baseline, strict=True):
        if dd is not None and base is not None and dd > rules.F18_DRAWDOWN_FRAC:
            ratios.append(t.notional / base)
            refs.append(t.trade_id)
    need = rules.MIN_N[fid][0]
    if len(ratios) < need:
        return _too_few(
            ctx,
            fid,
            label,
            unit,
            needs_more(
                len(ratios), need, f"entries made in a drawdown over {rules.F18_DRAWDOWN_FRAC:.0%}"
            ),
            len(ratios),
        )
    r = np.asarray(ratios)
    m = _stat_ci(
        ctx,
        [r],
        lambda a: float(np.median(a)),
        float(np.median(r)),
        unit,
        len(r),
        need,
        refs=refs,
        vec=lambda a: np.median(a, 1),
        relative=True,
    )
    return _result(fid, label, m)


FEATURES: tuple[Callable[[Context], MetricResult], ...] = (
    f01_post_loss_reentry,
    f02_post_loss_size_step_up,
    f03_same_direction_reentry,
    f04_loss_streak_escalation,
    f05_streak_size_sensitivity,
    f06_activity_burstiness,
    f07_fee_drag,
    f08_hold_time_asymmetry,
    f09_payoff_asymmetry,
    f10_stop_discipline,
    f11_sizing_instability,
    f12_averaging_down,
    f15_selectivity,
    f18_post_drawdown_size,
)


def compute_features(ctx: Context) -> list[MetricResult]:
    from quorum.engine.behavioral.sim_features import (
        SIM_FEATURES,
        f06_activity_sim,
        f10_stop_discipline_sim,
        f15_selectivity_sim,
    )

    sim_variant = {
        f06_activity_burstiness: f06_activity_sim,  # D-038
        f10_stop_discipline: f10_stop_discipline_sim,  # D-038
        f15_selectivity: f15_selectivity_sim,  # D-028
    }

    out = []
    for f in FEATURES:
        # journal and simulator variants (METRICS.md §2): decision points decide
        if f in sim_variant and ctx.has("non_trade_decisions"):
            out.append(sim_variant[f](ctx))
        else:
            out.append(f(ctx))
    out += [f(ctx) for f in SIM_FEATURES]
    return sorted(out, key=lambda r: int(r.id[1:]))
