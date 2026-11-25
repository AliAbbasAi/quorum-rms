"""Session -> ordered balance events for prop replay (PROP_RULES.md §3 step 1).

Journal mode sees only closed-trade PnL, so each event is one closed trade.
Sizing (D-020):
  return_scaled  each trade's PnL as a fraction of the trader's equity at open is
                 applied to the evaluation account's current balance (needs a balance)
  raw_dollars    the trade's PnL in quote currency is applied unchanged
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from typing import Literal

from quorum.engine.context import Context
from quorum.ingestion.parse import get_tz
from quorum.schemas.canonical import CanonicalTrade
from quorum.schemas.prop import RuleSet

Sizing = Literal["return_scaled", "raw_dollars"]


@dataclass(frozen=True)
class Timeline:
    trades: list[CanonicalTrade]  # ordered by close time
    amounts: list[float]  # fraction of balance (return_scaled) or currency (raw_dollars)
    sizing: Sizing
    days: list[int] | None  # trading-day ordinal of each close (reset-aware); None = no clock
    open_days: list[int] | None  # trading-day ordinal of each open; None = no open times
    day_dates: dict[int, date]
    risk_pct: list[float | None]  # risk at open as % of the trader's equity
    leverage: list[float | None]
    weekend: list[bool] | None  # position held across a Saturday/Sunday; None = unknown


def reset_offset(rs: RuleSet) -> timedelta:
    h, m = rs.daily_reset_time.split(":")
    return timedelta(hours=int(h), minutes=int(m))


def trading_day(t: datetime, tz: tzinfo, offset: timedelta) -> date:
    """The trading day a timestamp belongs to: local date after subtracting the reset time.

    Example: reset 00:30 UTC -> 00:29 UTC still belongs to the previous day. DST is handled
    by the IANA zone (local wall-clock time is used).
    """
    return (t.astimezone(tz) - offset).date()


def _spans_weekend(t: CanonicalTrade, rs: RuleSet) -> bool:
    tz = get_tz(rs.day_boundary_tz)
    start = t.opened_at.astimezone(tz).date()
    end = t.closed_at.astimezone(tz).date()
    d = start
    while d <= end:
        if d.weekday() >= 5:
            return True
        d += timedelta(days=1)
    return False


def build_timeline(ctx: Context, rs: RuleSet, sizing: Sizing) -> Timeline:
    if sizing == "return_scaled" and not ctx.has("equity"):
        raise ValueError("return_scaled sizing needs a starting balance")
    open_index = {t.trade_id: i for i, t in enumerate(ctx.trades)}
    by_close = sorted(ctx.trades, key=lambda t: (t.closed_at, t.trade_id))

    amounts: list[float] = []
    risk_pct: list[float | None] = []
    for t in by_close:
        eq = ctx.equity_at_open[open_index[t.trade_id]]
        if sizing == "return_scaled":
            if eq is None or eq <= 0:
                raise ValueError(f"trade {t.trade_id}: equity at open is not positive")
            amounts.append(t.net_pnl / eq)
        else:
            amounts.append(t.net_pnl)
        risk_pct.append(
            100.0 * t.risk_amount / eq if t.risk_amount is not None and eq and eq > 0 else None
        )

    days: list[int] | None = None
    open_days: list[int] | None = None
    day_dates: dict[int, date] = {}
    tz = get_tz(rs.day_boundary_tz)
    off = reset_offset(rs)
    if ctx.clock_ok:
        days = []
        for t in by_close:
            d = trading_day(t.closed_at, tz, off)
            days.append(d.toordinal())
            day_dates[d.toordinal()] = d
    if ctx.timing_ok:
        open_days = [trading_day(t.opened_at, tz, off).toordinal() for t in by_close]

    weekend = [_spans_weekend(t, rs) for t in by_close] if ctx.timing_ok else None
    return Timeline(
        trades=by_close,
        amounts=amounts,
        sizing=sizing,
        days=days,
        open_days=open_days,
        day_dates=day_dates,
        risk_pct=risk_pct,
        leverage=[t.leverage for t in by_close],
        weekend=weekend,
    )
