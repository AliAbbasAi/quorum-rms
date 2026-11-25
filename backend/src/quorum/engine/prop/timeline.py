"""Session -> ordered balance events for prop replay (PROP_RULES.md §3 step 1).

Journal mode sees only closed-trade PnL, so each event is one closed trade.
Sizing (D-020):
  return_scaled  each trade's PnL as a fraction of the trader's equity at open is
                 applied to the evaluation account's current balance (needs a balance)
  raw_dollars    the trade's PnL in quote currency is applied unchanged
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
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
    days: list[int] | None  # day ordinal of each close in day_boundary_tz; None = no clock
    day_dates: dict[int, date]
    risk_pct: list[float | None]  # risk at open as % of the trader's equity
    leverage: list[float | None]
    weekend: list[bool] | None  # position held across a Saturday/Sunday; None = unknown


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
    day_dates: dict[int, date] = {}
    if ctx.clock_ok:
        tz = get_tz(rs.day_boundary_tz)
        days = []
        for t in by_close:
            d = t.closed_at.astimezone(tz).date()
            days.append(d.toordinal())
            day_dates[d.toordinal()] = d

    weekend = [_spans_weekend(t, rs) for t in by_close] if ctx.timing_ok else None
    return Timeline(
        trades=by_close,
        amounts=amounts,
        sizing=sizing,
        days=days,
        day_dates=day_dates,
        risk_pct=risk_pct,
        leverage=[t.leverage for t in by_close],
        weekend=weekend,
    )
