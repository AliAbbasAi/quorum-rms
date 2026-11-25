"""Derived series shared by behavioral and systematic metrics (METRICS.md §1)."""

from __future__ import annotations

import bisect
import statistics
from dataclasses import dataclass
from itertools import accumulate

import numpy as np

from quorum import rules
from quorum.engine.evidence import MeasuredFactory
from quorum.schemas.canonical import CanonicalSession, CanonicalTrade


@dataclass(frozen=True)
class Context:
    session: CanonicalSession
    trades: list[CanonicalTrade]  # forced closes excluded, ordered by (opened_at, closed_at)
    factory: MeasuredFactory
    seed: int
    n_forced: int
    timing_ok: bool  # every trade has real opening and closing times
    clock_ok: bool  # every trade has a real closing time (day / session analysis possible)
    next_entry: list[int | None]  # first trade opened at/after this trade closed
    latency_min: list[float | None]  # minutes from close to that next entry
    tau_min: float
    tau_n: int  # post-win latencies used to personalise tau
    baseline: list[float | None]  # rolling median notional of previous entries
    equity_at_open: list[float | None]
    drawdown_at_open: list[float | None]  # 1 - equity / running peak

    @property
    def n(self) -> int:
        return len(self.trades)

    def has(self, cap: str) -> bool:
        return cap in self.session.capabilities


def build_context(session: CanonicalSession, seed: int = rules.DEFAULT_SEED) -> Context:
    forced = [t for t in session.trades if t.is_forced_close]
    trades = sorted(
        (t for t in session.trades if not t.is_forced_close),
        key=lambda t: (t.opened_at, t.closed_at, t.trade_id),
    )
    n = len(trades)
    clock_ok = n > 0 and all(t.field_provenance.get("closed_at") != "missing" for t in trades)
    timing_ok = clock_ok and all(t.field_provenance.get("opened_at") != "missing" for t in trades)

    opens = [t.opened_at for t in trades]
    next_entry: list[int | None] = []
    latency: list[float | None] = []
    for i, t in enumerate(trades):
        j = max(bisect.bisect_left(opens, t.closed_at), i + 1)
        if j < n:
            next_entry.append(j)
            latency.append((trades[j].opened_at - t.closed_at).total_seconds() / 60.0)
        else:
            next_entry.append(None)
            latency.append(None)

    post_win = [
        lat
        for t, lat in zip(trades, latency, strict=True)
        if t.outcome == "win" and lat is not None
    ]
    tau = rules.TAU_MAX_MINUTES
    if timing_ok and len(post_win) >= rules.TAU_MIN_SAMPLES:
        tau = min(tau, float(np.percentile(post_win, rules.TAU_PERCENTILE)))

    baseline: list[float | None] = []
    for i in range(n):
        prev = [t.notional for t in trades[max(0, i - rules.BASELINE_WINDOW) : i]]
        baseline.append(statistics.median(prev) if len(prev) >= rules.BASELINE_MIN else None)

    equity_at_open: list[float | None] = [None] * n
    drawdown_at_open: list[float | None] = [None] * n
    start = session.account.starting_balance
    if start is not None:
        by_close = sorted(trades, key=lambda t: t.closed_at)
        close_times = [t.closed_at for t in by_close]
        # equity[k] = closed-trade balance after k closes (equity[0] = start)
        equity = list(accumulate((t.net_pnl for t in by_close), initial=start))
        peaks = list(accumulate(equity, max))
        for i, t in enumerate(trades):
            k = bisect.bisect_right(close_times, t.opened_at)
            equity_at_open[i] = equity[k]
            peak = peaks[k]
            drawdown_at_open[i] = 1.0 - equity[k] / peak if peak > 0 else None

    return Context(
        session=session,
        trades=trades,
        factory=MeasuredFactory(session.data_origin),
        seed=seed,
        n_forced=len(forced),
        timing_ok=timing_ok,
        clock_ok=clock_ok,
        next_entry=next_entry,
        latency_min=latency,
        tau_min=tau,
        tau_n=len(post_win),
        baseline=baseline,
        equity_at_open=equity_at_open,
        drawdown_at_open=drawdown_at_open,
    )
