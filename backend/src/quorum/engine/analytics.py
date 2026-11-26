"""Analytics views (STE-3, D-034): equity, drawdown, daily P&L, breakdowns and costs.

Accounting views use every closed trade (forced closes move the balance too). Breakdowns reuse the
report's S01 / S03 / S05 on the group's trades, so they follow the same evidence rules (forced
closes excluded, minimum sample sizes). Summary numbers are `Measured`; per-trade and per-day
series are chart series (D-024).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

import numpy as np
from pydantic import BaseModel, ConfigDict

from quorum.engine.context import build_context
from quorum.engine.systematic.metrics import s01_win_rate, s03_expectancy, s05_profit_factor
from quorum.schemas.canonical import CanonicalSession, CanonicalTrade
from quorum.schemas.measured import Measured
from quorum.schemas.report import MetricResult

TimeFn = Callable[[datetime], datetime]  # display shift (hidden-date simulator sessions)


class EquityPointOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    time: int  # epoch seconds of the close (shifted when dates are hidden)
    trade_id: str
    balance: float
    drawdown_pct: float  # below the running peak, % of the peak


class DayOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    day: str  # YYYY-MM-DD (UTC, shifted when dates are hidden)
    net_pnl: float
    trades: int


class GroupOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    by: str  # side | symbol | exit_reason
    key: str
    trades: int
    net_pnl: Measured
    win_rate: MetricResult
    expectancy: MetricResult
    profit_factor: MetricResult


class CostsOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    gross_pnl: Measured  # before fees, funding (slippage is already inside fill prices)
    fees: Measured
    funding: Measured
    slippage: Measured  # cost of adverse slippage on fills (simulator); not_computable otherwise
    net_pnl: Measured


class AnalyticsOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    scope: str  # session | account
    currency: str
    start_balance: float | None  # configuration (whitelisted)
    trades: int
    net_pnl: Measured
    return_pct: Measured
    max_drawdown_pct: Measured
    equity: list[EquityPointOut]
    daily: list[DayOut]
    groups: list[GroupOut]
    costs: CostsOut
    notes: list[str]


def _sub(session: CanonicalSession, trades: Sequence[CanonicalTrade]) -> CanonicalSession:
    return session.model_copy(update={"trades": list(trades), "decisions": []})


def analytics(
    session: CanonicalSession,
    *,
    scope: str = "session",
    slippage_cost: float | None = None,
    shift: TimeFn | None = None,
    keep_order: bool = False,
) -> AnalyticsOut:
    """`keep_order`: the trades are already in balance order (an account chains its sessions,
    which may replay overlapping periods), so do not re-sort them by close time."""
    ctx = build_context(session)
    f = ctx.factory
    cur = session.account.currency
    start = session.account.starting_balance
    show = shift or (lambda t: t)
    trades = (
        list(session.trades)
        if keep_order
        else sorted(session.trades, key=lambda t: (t.closed_at, t.trade_id))
    )
    n = len(trades)
    nets = np.asarray([t.net_pnl for t in trades], dtype=float)
    ids = [t.trade_id for t in trades]
    notes: list[str] = []

    # equity and drawdown (all closed trades, net of fees and funding)
    base = start if start is not None else 0.0
    if start is None:
        notes.append("No starting balance: the curve starts at 0 and returns are not computed.")
    curve = base + np.cumsum(nets) if n else np.asarray([], dtype=float)
    peaks = np.maximum.accumulate(np.concatenate([[base], curve]))[1:] if n else curve
    dd = np.where(peaks > 0, 100 * (peaks - curve) / peaks, 0.0) if n else curve
    equity = [
        EquityPointOut(
            time=int(show(t.closed_at).timestamp()),
            trade_id=t.trade_id,
            balance=float(curve[i]),
            drawdown_pct=float(dd[i]),
        )
        for i, t in enumerate(trades)
    ]
    if not ctx.clock_ok:
        notes.append("No timestamps in this history: daily P&L and the calendar are not available.")

    # daily P&L by UTC day of the close
    days: dict[str, list[float]] = defaultdict(list)
    if ctx.clock_ok:
        for t in trades:
            days[show(t.closed_at).astimezone(UTC).strftime("%Y-%m-%d")].append(t.net_pnl)
    daily = [DayOut(day=d, net_pnl=float(sum(v)), trades=len(v)) for d, v in sorted(days.items())]

    # breakdowns: report metrics on each group (forced closes excluded, like the report)
    groups: list[GroupOut] = []
    keys: tuple[tuple[str, Callable[[CanonicalTrade], str]], ...] = (
        ("side", lambda t: t.side),
        ("symbol", lambda t: t.symbol),
        ("exit_reason", lambda t: t.exit_reason or "unknown"),
    )
    for by, key_of in keys:
        buckets: dict[str, list[CanonicalTrade]] = defaultdict(list)
        for t in trades:
            buckets[str(key_of(t))].append(t)
        for key, ts in sorted(buckets.items()):
            gctx = build_context(_sub(session, ts))
            g_net = float(sum(t.net_pnl for t in ts))
            groups.append(
                GroupOut(
                    by=by,
                    key=key,
                    trades=len(ts),
                    net_pnl=f.observed(g_net, cur, n_obs=len(ts), refs=[t.trade_id for t in ts]),
                    win_rate=s01_win_rate(gctx),
                    expectancy=s03_expectancy(gctx),
                    profit_factor=s05_profit_factor(gctx),
                )
            )

    # costs
    fees = float(sum(t.fees or 0.0 for t in trades))
    funding = float(sum(t.funding or 0.0 for t in trades))
    net = float(nets.sum()) if n else 0.0
    gross = net + fees - funding
    refs = ids
    costs = CostsOut(
        gross_pnl=f.observed(gross, cur, n_obs=n, refs=refs)
        if n
        else f.missing("insufficient_data", "no closed trades", cur),
        fees=f.observed(fees, cur, n_obs=n, refs=refs)
        if n
        else f.missing("insufficient_data", "no closed trades", cur),
        funding=f.observed(funding, cur, n_obs=n, refs=refs)
        if n
        else f.missing("insufficient_data", "no closed trades", cur),
        slippage=f.observed(slippage_cost, cur, n_obs=max(n, 1))
        if slippage_cost is not None
        else f.missing("not_computable", "slippage is only recorded by the simulator", cur),
        net_pnl=f.observed(net, cur, n_obs=n, refs=refs)
        if n
        else f.missing("insufficient_data", "no closed trades", cur),
    )

    def need_trades(unit: str) -> Measured:
        return f.missing("insufficient_data", "no closed trades", unit)

    return AnalyticsOut(
        scope=scope,
        currency=cur,
        start_balance=start,
        trades=n,
        net_pnl=costs.net_pnl,
        return_pct=f.observed(100 * net / start, "% of starting balance", n_obs=n, refs=refs)
        if n and start
        else (
            need_trades("% of starting balance")
            if not n
            else f.missing("not_computable", "needs a starting balance", "% of starting balance")
        ),
        max_drawdown_pct=f.observed(
            float(dd.max()), "% from peak", n_obs=n, refs=[ids[int(np.argmax(dd))]]
        )
        if n
        else need_trades("% from peak"),
        equity=equity,
        daily=daily,
        groups=groups,
        costs=costs,
        notes=notes,
    )
