"""Live, equity-based limit checks for simulator sessions (PROP_RULES §3: "sim mode is exact").

Called once per bar with the account's closed balance and its equity at the bar's close and at
its worst intrabar price. Implements the same profile semantics as `core.replay` (D-020, D-023),
but on equity, plus the rules a journal cannot see: open risk and weekend holding.
Targets, minimum days and consistency are decided after the session by `core.replay`.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from quorum.engine.prop.core import EPS
from quorum.schemas.prop import RuleSet


class LiveBreach(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule: str
    bar: int
    value_pct: float
    limit: float


class LiveFloors(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_floor: float | None = None
    max_loss_floor: float | None = None
    open_risk_floor: float | None = None  # floating P&L may not reach this (negative)


class LiveState(BaseModel):
    """Serialisable state of a live check (persisted with the simulator run)."""

    model_config = ConfigDict(extra="forbid")

    start: float
    day: int | None = None
    day_start_balance: float = 0.0
    day_start_equity: float = 0.0
    last_balance: float = 0.0
    last_equity: float = 0.0
    hwm_balance: float = 0.0
    hwm_eod: float = 0.0
    hwm_equity: float = 0.0
    locked: bool = False
    floors: LiveFloors = LiveFloors()
    breach: LiveBreach | None = None

    @classmethod
    def begin(cls, start: float) -> LiveState:
        return cls(
            start=start,
            day_start_balance=start,
            day_start_equity=start,
            last_balance=start,
            last_equity=start,
            hwm_balance=start,
            hwm_eod=start,
            hwm_equity=start,
        )


def initial_floors(rs: RuleSet, start: float) -> LiveFloors:
    """Floors at the session start, before any candle: every basis is anchored at `start` then
    (D-033, so the limits panel shows them from the first screen)."""
    lim = rs.limits
    return LiveFloors(
        daily_floor=start - lim.daily_loss_pct / 100.0 * start if lim.daily_loss_pct else None,
        max_loss_floor=start - lim.max_loss_pct / 100.0 * start if lim.max_loss_pct else None,
        open_risk_floor=-lim.max_open_risk_pct / 100.0 * start if lim.max_open_risk_pct else None,
    )


def live_update(
    rs: RuleSet,
    st: LiveState,
    *,
    bar: int,
    day: int,
    balance: float,
    equity_close: float,
    equity_worst: float,
    floating_worst: float,
    weekend_open: bool = False,
) -> LiveState:
    """Advance the live check by one bar. Returns the new state (breach set on violation)."""
    if st.breach is not None:
        return st
    lim = rs.limits
    s = st.model_copy(deep=True)
    start = s.start
    le = rs.breach_op == "le"

    def breached(value: float, floor: float) -> bool:
        return value <= floor + EPS * start if le else value < floor - EPS * start

    if s.day is None or day != s.day:
        if s.day is not None:
            s.hwm_eod = max(s.hwm_eod, s.last_balance)
        s.day = day
        s.day_start_balance = s.last_balance
        s.day_start_equity = s.last_equity

    floors = LiveFloors()
    # 1. max loss on equity
    if lim.max_loss_pct is not None:
        p = lim.max_loss_pct / 100.0
        kind = lim.max_loss_type
        ref = (
            start
            if kind == "static"
            else s.hwm_balance
            if kind == "trailing_intraday"
            else s.hwm_eod
            if kind == "trailing_eod"
            else s.hwm_equity
        )
        floor = ref - p * start
        if kind != "static" and lim.max_loss_lock_at_initial:
            floor = min(floor, start)
        if s.locked:
            floor, ref = start, start
        floors.max_loss_floor = floor
        if breached(equity_worst, floor):
            s.breach = LiveBreach(
                rule="max_loss",
                bar=bar,
                value_pct=100 * (ref - equity_worst) / start,
                limit=lim.max_loss_pct,
            )
    # 2. daily loss on equity
    if s.breach is None and lim.daily_loss_pct is not None:
        basis = lim.daily_loss_basis
        if basis == "max_open_balance_equity":
            anchor = max(s.day_start_balance, s.day_start_equity)
        elif basis == "start_of_day_equity":
            anchor = s.day_start_equity
        else:
            anchor = s.day_start_balance
        reference = start if basis == "initial_balance" else anchor
        floor = anchor - lim.daily_loss_pct / 100.0 * reference
        floors.daily_floor = floor
        if breached(equity_worst, floor):
            s.breach = LiveBreach(
                rule="daily_loss",
                bar=bar,
                value_pct=100 * (anchor - equity_worst) / reference,
                limit=lim.daily_loss_pct,
            )
    # 3. open risk: combined floating loss (FundingPips Zero: touching the limit breaches)
    if lim.max_open_risk_pct is not None:
        floor = -lim.max_open_risk_pct / 100.0 * start
        floors.open_risk_floor = floor
        if s.breach is None and floating_worst <= floor + EPS * start:
            s.breach = LiveBreach(
                rule="max_open_risk",
                bar=bar,
                value_pct=-100 * floating_worst / start,
                limit=lim.max_open_risk_pct,
            )
    # 4. weekend holding
    if s.breach is None and lim.weekend_holding == "forbidden" and weekend_open:
        s.breach = LiveBreach(rule="weekend_holding", bar=bar, value_pct=1.0, limit=0.0)

    # update highs after the check (a new high is never a breach)
    s.hwm_balance = max(s.hwm_balance, balance)
    s.hwm_equity = max(s.hwm_equity, equity_close)
    if lim.trailing_lock_after_profit_pct is not None and not s.locked:
        high = s.hwm_equity if lim.max_loss_type == "trailing_equity" else s.hwm_balance
        if high >= start * (1 + lim.trailing_lock_after_profit_pct / 100.0) - EPS * start:
            s.locked = True
    s.last_balance, s.last_equity = balance, equity_close
    s.floors = floors
    return s
