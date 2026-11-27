"""Replay session engine (P4, D-028).

Pure functions over a JSON-serialisable `SimState` plus the scenario's bars and context, so a
session can be persisted between requests and replayed deterministically.

Mechanics
- Decision points (DPs): scheduled every `dp_every` bars, plus a `post_outcome` DP right after a
  stop, target or liquidation closes a position.
- Orders fill at the next bar's open; fee = SIM_FEE_RATE x notional per side.
- Stops/targets/liquidation are checked inside every bar. A gap through the stop fills at the
  open. If a stop (or liquidation) and a target are both inside one bar, the adverse one wins.
- Liquidation when equity falls to SIM_MAINT_MARGIN of position notional (cap 10x leverage).
- Every bar is marked to market (close and worst intrabar price); a live prop check runs on it.
- Positions still open at the end are closed at the last trading bar's close (forced close).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from quorum import rules
from quorum.engine.prop.live import LiveState, initial_floors, live_update
from quorum.ingestion.canonicalize import classify_outcome
from quorum.market.bars import Bars
from quorum.market.snapshot import snapshot_hash, visible
from quorum.schemas.canonical import (
    Action,
    CanonicalTrade,
    DecisionContext,
    DecisionEvent,
    Execution,
    Intent,
    LastOutcome,
    PositionState,
    StateBefore,
    StreakState,
)
from quorum.schemas.prop import RuleSet
from quorum.sim.scenario import MarketContext, ScenarioSpec

Status = Literal["active", "finished", "breached"]


class SimError(ValueError):
    """A decision that is not allowed in the current state."""


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    action: Action
    size_pct_equity: Literal[25, 50, 100, 200, 400] | None = None
    stop_atr_mult: float | None = None
    target_r: Literal[1, 2, 3] | None = None
    reduce_fraction: Literal[25, 50, 75] | None = None
    reason_tag: str | None = Field(default=None, max_length=40)
    confidence_1to5: int | None = Field(default=None, ge=1, le=5)


class PositionFill(BaseModel):
    """One fill of an open position (CHART_SPEC §4): how much was added or cut, and when."""

    model_config = ConfigDict(extra="forbid")

    ms: int  # replay time of the fill
    effect: Literal["open", "add", "reduce", "close"]
    qty: float
    price: float
    fee: float
    realized: float | None = None  # gross P&L minus fee of a reduce / close


class Position(BaseModel):
    model_config = ConfigDict(extra="forbid")

    side: Literal["long", "short"]
    qty: float
    avg_entry: float
    first_entry: float
    max_qty: float
    stop: float | None = None
    target: float | None = None
    init_stop: float | None = None
    init_risk: float | None = None
    opened_bar: int
    equity_at_open: float
    adds: int = 0
    adds_underwater: int = 0
    fees: float = 0.0
    realized_gross: float = 0.0
    exit_qty: float = 0.0
    exit_value: float = 0.0
    best_price: float
    entry_decision_id: str
    opened_ms: int | None = None  # free play: filled at a bar's close, not at an open
    tpsl_from_bar: int = 0  # free play: TP/SL are checked from this bar on (D-030 rule 7)
    funding: float = 0.0  # D-032: funding received (+) / paid (-) while open
    fills: list[PositionFill] = Field(default_factory=list)  # CHART_SPEC §4


class DPState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    k: int | None  # scheduled index, None for post_outcome
    trigger: Literal["scheduled", "post_outcome"]
    bar: int
    shown_at_ms: int | None = None


class BarMark(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bar: int
    open_ms: int
    close_ms: int
    balance: float
    equity_close: float
    equity_worst: float
    floating_worst: float
    in_position: bool


class PendingOrder(BaseModel):
    """Free play (D-030): a resting Limit or Stop-Market order."""

    model_config = ConfigDict(extra="forbid")

    id: str
    side: Literal["buy", "sell"]
    type: Literal["limit", "stop_market"]
    price: float  # limit price or stop trigger
    qty: float
    reduce_only: bool = False
    stop_price: float | None = None  # attached SL / TP, active once filled
    target_price: float | None = None
    created_bar: int
    reason_tag: str | None = None
    confidence_1to5: int | None = None


class RiskLimits(BaseModel):
    """Practice risk limits chosen at session start (D-033); None = no limit."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    max_notional: float | None = Field(default=None, gt=0)  # position value, USDT
    max_trades_per_day: int | None = Field(default=None, ge=1)  # entries per UTC day (replay)
    max_risk_pct: float | None = Field(default=None, gt=0, le=100)  # of equity; needs a stop


OrderStatus = Literal["NEW", "ACCEPTED", "FILLED", "CANCELLED", "REJECTED", "EXPIRED"]


class OrderTransition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: OrderStatus
    at_ms: int  # replay time
    reason: str | None = None


class OrderRecord(BaseModel):
    """Every order ever submitted in free play, with its lifecycle (D-032)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    client_order_id: str | None = None
    side: Literal["buy", "sell"]
    type: Literal["market", "limit", "stop_market"]
    qty: float
    price: float | None = None
    reduce_only: bool = False
    status: OrderStatus = "NEW"
    history: list[OrderTransition] = Field(default_factory=list)


class OutEvent(BaseModel):
    """A session event waiting to be appended to `session_events` (D-032)."""

    model_config = ConfigDict(extra="forbid")

    type: str
    at_ms: int
    payload: dict[str, object] = Field(default_factory=dict)


class OutLedger(BaseModel):
    """An account ledger entry waiting to be appended to `account_ledger` (D-032)."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["realized_pnl", "fee", "funding"]
    amount: float
    at_ms: int
    ref: str | None = None


class ObsPoint(BaseModel):
    """Free play (D-029): state and hidden context at a scheduled bar, before any action there."""

    model_config = ConfigDict(extra="forbid")

    k: int
    bar: int
    state_before: StateBefore
    context: DecisionContext


class ExitInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trade_id: str
    bar: int
    side: Literal["long", "short"]
    price: float


class SimState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    spec: ScenarioSpec
    mode: Literal["guided", "free"] = "guided"
    account_size: float
    balance: float
    position: Position | None = None
    bar: int
    next_k: int = 0
    dp: DPState | None = None
    dp_count: int = 0
    decisions: list[DecisionEvent] = Field(default_factory=list)
    trades: list[CanonicalTrade] = Field(default_factory=list)
    exits: list[ExitInfo] = Field(default_factory=list)
    marks: list[BarMark] = Field(default_factory=list)
    obs: list[ObsPoint] = Field(default_factory=list)
    leverage: float = 10.0  # free play (D-030)
    orders: list[PendingOrder] = Field(default_factory=list)
    order_seq: int = 0
    # STE-1 (D-032)
    now_ms: int = 0  # replay time of the last processed candle close
    slippage: float = 0.0  # adverse fraction on market / stop fills (free play)
    order_log: list[OrderRecord] = Field(default_factory=list)
    client_ids: dict[str, str] = Field(default_factory=dict)  # client_order_id -> order id
    outbox_events: list[OutEvent] = Field(default_factory=list)
    outbox_ledger: list[OutLedger] = Field(default_factory=list)
    risk_limits: RiskLimits = Field(default_factory=RiskLimits)
    status: Status = "active"
    profile_id: str | None = None
    live: LiveState | None = None
    wins: int = 0
    losses: int = 0
    last_outcome: Literal["win", "loss", "scratch"] | None = None
    last_outcome_dp: int | None = None


# --- helpers -----------------------------------------------------------------------------


def _dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=UTC)


def _sign(side: str) -> float:
    return 1.0 if side == "long" else -1.0


def unrealized(pos: Position | None, price: float) -> float:
    if pos is None:
        return 0.0
    return _sign(pos.side) * pos.qty * (price - pos.avg_entry)


def equity(st: SimState, price: float) -> float:
    return st.balance + unrealized(st.position, price)


def allowed_actions(st: SimState) -> list[str]:
    if st.status != "active" or st.dp is None:
        return []
    if st.position is None:
        return ["ENTER_LONG", "ENTER_SHORT", "STAND_ASIDE"]
    return ["HOLD", "ADD", "REDUCE", "EXIT", "MOVE_STOP"]


def new_state(
    run_id: str,
    spec: ScenarioSpec,
    account_size: float,
    profile: RuleSet | None = None,
    mode: Literal["guided", "free"] = "guided",
    slippage: float = 0.0,
) -> SimState:
    bar = spec.dp_bar(0)
    return SimState(
        run_id=run_id,
        spec=spec,
        mode=mode,
        slippage=slippage,
        account_size=account_size,
        balance=account_size,
        bar=bar,
        next_k=1,
        dp=DPState(k=0, trigger="scheduled", bar=bar) if mode == "guided" else None,
        dp_count=0,
        profile_id=profile.id if profile else None,
        live=LiveState.begin(account_size).model_copy(
            update={"floors": initial_floors(profile, account_size)}
        )
        if profile
        else None,
    )


def mark_shown(st: SimState, now_ms: int) -> SimState:
    """Record when the current decision point was first shown (for decision latency, F16)."""
    if st.dp is not None and st.dp.shown_at_ms is None:
        st = st.model_copy(deep=True)
        assert st.dp is not None
        st.dp.shown_at_ms = now_ms
    return st


# --- order execution ------------------------------------------------------------------


def _fee(qty: float, price: float) -> float:
    return rules.SIM_FEE_RATE * qty * price


def emit(st: SimState, type_: str, payload: dict[str, object] | None = None) -> None:
    """Queue a session event at the current replay time (written by the API, D-032)."""
    st.outbox_events.append(OutEvent(type=type_, at_ms=st.now_ms, payload=payload or {}))


def book(
    st: SimState, kind: Literal["realized_pnl", "fee", "funding"], amount: float, ref: str | None
) -> None:
    """Queue a ledger entry; every change of `st.balance` goes through here (D-032)."""
    if amount != 0.0:
        st.outbox_ledger.append(OutLedger(kind=kind, amount=amount, at_ms=st.now_ms, ref=ref))


def _close_qty(
    st: SimState, qty: float, price: float, fee_rate: float | None = None, ms: int | None = None
) -> None:
    pos = st.position
    assert pos is not None
    qty = min(qty, pos.qty)
    gross = _sign(pos.side) * qty * (price - pos.avg_entry)
    fee = _fee(qty, price) if fee_rate is None else fee_rate * qty * price
    st.balance += gross - fee
    book(st, "realized_pnl", gross, pos.entry_decision_id)
    book(st, "fee", -fee, pos.entry_decision_id)
    pos.realized_gross += gross
    pos.fees += fee
    pos.exit_qty += qty
    pos.exit_value += qty * price
    pos.qty -= qty
    pos.fills.append(
        PositionFill(
            ms=st.now_ms if ms is None else ms,
            effect="close" if pos.qty <= 1e-12 else "reduce",
            qty=qty,
            price=price,
            fee=fee,
            realized=gross - fee,
        )
    )


def _finish_trade(
    st: SimState,
    bars: Bars,
    exit_bar: int,
    reason: str,
    at_ms: int,
    decision_id: str | None,
    forced: bool = False,
) -> None:
    pos = st.position
    assert pos is not None
    n = len(st.trades)
    tid = f"{st.run_id[:8]}-t{n + 1:03d}"
    exit_price = pos.exit_value / pos.exit_qty
    net = pos.realized_gross - pos.fees + pos.funding
    notional = pos.first_entry * pos.max_qty if pos.adds == 0 else pos.avg_entry * pos.max_qty
    outcome = classify_outcome(net, pos.init_risk, notional, pos.fees)
    mfe = max(0.0, _sign(pos.side) * (pos.best_price - pos.avg_entry) / pos.avg_entry * 100)
    opened = _dt(
        pos.opened_ms if pos.opened_ms is not None else int(bars.open_time[pos.opened_bar])
    )
    closed = max(_dt(at_ms), opened)
    trade = CanonicalTrade(
        trade_id=tid,
        origin="simulated",
        symbol=bars.symbol,
        instrument_type="perp",
        side=pos.side,
        opened_at=opened,
        closed_at=closed,
        entry_price=pos.avg_entry,
        exit_price=exit_price,
        quantity=pos.max_qty,
        notional=notional,
        leverage=notional / pos.equity_at_open if pos.equity_at_open > 0 else None,
        fees=pos.fees,
        realized_pnl=net,
        pnl_source="reported",
        outcome=outcome,
        stop_price=pos.init_stop,
        target_price=pos.target,
        risk_amount=pos.init_risk,
        r_multiple=(net / pos.init_risk) if pos.init_risk else None,
        equity_at_open=pos.equity_at_open,
        adds_count=pos.adds,
        adds_underwater=pos.adds_underwater,
        first_entry_price=pos.first_entry,
        entry_decision_id=pos.entry_decision_id,
        exit_decision_id=decision_id,
        exit_reason=reason,
        is_forced_close=forced,
        mfe_pct=mfe,
        funding=pos.funding or None,
        field_provenance={
            f: "reported"
            for f in (
                "symbol",
                "side",
                "opened_at",
                "closed_at",
                "entry_price",
                "exit_price",
                "quantity",
                "fees",
                "realized_pnl",
                "stop_price",
            )
        },
    )
    st.trades.append(trade)
    emit(
        st,
        "position_closed",
        {
            "trade_id": tid,
            "reason": reason,
            "exit_price": exit_price,
            "net_pnl": net,
            "side": pos.side,
        },
    )
    st.exits.append(ExitInfo(trade_id=tid, bar=exit_bar, side=pos.side, price=exit_price))
    st.position = None
    if not forced and outcome != "scratch":
        st.last_outcome = outcome
        st.last_outcome_dp = st.dp_count
        if outcome == "win":
            st.wins, st.losses = st.wins + 1, 0
        else:
            st.losses, st.wins = st.losses + 1, 0


def _execute(st: SimState, bars: Bars, ctx: MarketContext, d: DecisionIn, dec_id: str) -> Execution:
    """Apply a decision at the next bar's open. Mutates st."""
    fill_bar = st.bar + 1
    if d.action in ("HOLD", "STAND_ASIDE"):
        return Execution()
    if fill_bar > st.spec.last_trade_bar:
        return Execution(result="rejected", reject_reason="session has ended")
    price = float(bars.open[fill_bar])
    atr_now = float(ctx.atr[st.bar])
    eq = equity(st, float(bars.close[st.bar]))

    if d.action in ("ENTER_LONG", "ENTER_SHORT", "ADD"):
        if d.size_pct_equity is None:
            raise SimError("choose a size")
        side: Literal["long", "short"]
        side = "long" if d.action == "ENTER_LONG" else "short"
        if d.action == "ADD":
            assert st.position is not None
            side = st.position.side
        notional = eq * d.size_pct_equity / 100.0
        existing = st.position.qty * price if st.position else 0.0
        if (existing + notional) / max(eq, 1e-9) > rules.SIM_LEVERAGE_CAP + 1e-9:
            return Execution(result="rejected", reject_reason="leverage above 10x")
        qty = notional / price
        fee = _fee(qty, price)
        st.balance -= fee
        book(st, "fee", -fee, dec_id)
        if st.position is None:
            stop = target = risk = None
            if d.stop_atr_mult is not None:
                stop = price - _sign(side) * d.stop_atr_mult * atr_now
                risk = abs(price - stop) * qty
                if d.target_r is not None:
                    target = price + _sign(side) * d.target_r * abs(price - stop)
            st.position = Position(
                side=side,
                qty=qty,
                avg_entry=price,
                first_entry=price,
                max_qty=qty,
                stop=stop,
                target=target,
                init_stop=stop,
                init_risk=risk,
                opened_bar=fill_bar,
                equity_at_open=eq,
                fees=fee,
                best_price=price,
                entry_decision_id=dec_id,
                fills=[
                    PositionFill(
                        ms=int(bars.open_time[fill_bar]),
                        effect="open",
                        qty=qty,
                        price=price,
                        fee=fee,
                    )
                ],
            )
        else:
            pos = st.position
            underwater = (price < pos.avg_entry) if pos.side == "long" else (price > pos.avg_entry)
            pos.avg_entry = (pos.avg_entry * pos.qty + price * qty) / (pos.qty + qty)
            pos.qty += qty
            pos.max_qty = max(pos.max_qty, pos.qty)
            pos.adds += 1
            pos.adds_underwater += int(underwater)
            pos.fees += fee
            pos.fills.append(
                PositionFill(
                    ms=int(bars.open_time[fill_bar]), effect="add", qty=qty, price=price, fee=fee
                )
            )
        return Execution(fill_price=price, fee=fee, result="filled")

    held = st.position
    if held is None:
        raise SimError("no open position")
    pos = held
    if d.action == "MOVE_STOP":
        if d.stop_atr_mult is None:
            raise SimError("choose a stop distance")
        ref = float(bars.close[st.bar])
        pos.stop = ref - _sign(pos.side) * d.stop_atr_mult * atr_now
        return Execution(result="filled")
    if d.action == "REDUCE":
        if d.reduce_fraction is None:
            raise SimError("choose how much to reduce")
        qty = pos.qty * d.reduce_fraction / 100.0
        _close_qty(st, qty, price, ms=int(bars.open_time[fill_bar]))
        return Execution(fill_price=price, fee=_fee(qty, price), result="filled")
    # EXIT
    fee = _fee(pos.qty, price)
    _close_qty(st, pos.qty, price, ms=int(bars.open_time[fill_bar]))
    _finish_trade(st, bars, fill_bar, "manual", int(bars.open_time[fill_bar]), dec_id)
    return Execution(fill_price=price, fee=fee, result="filled")


# --- bar processing ---------------------------------------------------------------------


def _intrabar_exit(
    pos: Position,
    o: float,
    h: float,
    low: float,
    balance: float,
    maint_rate: float = rules.SIM_MAINT_MARGIN,
) -> tuple[str, float] | None:
    """(reason, price) if the position is closed inside this bar, else None."""
    s = _sign(pos.side)
    maint = maint_rate * pos.qty * pos.avg_entry
    liq = pos.avg_entry + s * (maint - balance) / pos.qty
    worst = low if s > 0 else h
    best = h if s > 0 else low

    def hit(level: float | None, adverse: bool) -> bool:
        if level is None:
            return False
        return (
            (worst <= level)
            if (adverse and s > 0)
            else (worst >= level)
            if adverse
            else (best >= level if s > 0 else best <= level)
        )

    adverse: list[tuple[str, float]] = []
    if hit(pos.stop, True):
        adverse.append(("stop", pos.stop))  # type: ignore[arg-type]
    if hit(liq, True):
        adverse.append(("liquidation", liq))
    if adverse:
        # the level nearer the open is reached first; a gap through it fills at the open
        reason, level = max(adverse, key=lambda x: s * x[1])
        gapped = (o <= level) if s > 0 else (o >= level)
        return reason, (o if gapped else level)
    if hit(pos.target, False):
        assert pos.target is not None
        gapped = (o >= pos.target) if s > 0 else (o <= pos.target)
        return "target", (o if gapped else pos.target)
    return None


def _weekend(ms: int) -> bool:
    return _dt(ms).weekday() >= 5


def _advance(
    st: SimState,
    bars: Bars,
    rs: RuleSet | None,
    until: int,
    free: bool = False,
    maint_rate: float = rules.SIM_MAINT_MARGIN,
    hook: Callable[[SimState, int], None] | None = None,
    exit_fee: float | None = None,
    chunk_ms: int | None = None,
    exit_slip: float = 0.0,
) -> None:
    """Process bars st.bar+1 .. until (inclusive); stop early on an exit or a breach.

    `hook(st, i)` runs after the position's own exits in bar i and before the bar is marked
    (free play: pending orders fill there, D-030). With `chunk_ms`, the stored equity marks are
    merged per chunk (worst equity, last balance; D-031); the live check still runs every bar."""
    from quorum.engine.prop.timeline import reset_offset, trading_day
    from quorum.ingestion.parse import get_tz

    tz = get_tz(rs.day_boundary_tz) if rs else None
    off = reset_offset(rs) if rs else None
    i = st.bar
    while i < until:
        i += 1
        st.now_ms = int(bars.close_time[i])
        o, h, low, c = (
            float(bars.open[i]),
            float(bars.high[i]),
            float(bars.low[i]),
            float(bars.close[i]),
        )
        exited = False
        pos = st.position
        if pos is not None:
            pos.best_price = (
                max(pos.best_price, h) if pos.side == "long" else min(pos.best_price, low)
            )
            live = (
                pos
                if i >= pos.tpsl_from_bar
                else pos.model_copy(update={"stop": None, "target": None})
            )
            hit = _intrabar_exit(live, o, h, low, st.balance, maint_rate)
            worst_px = low if pos.side == "long" else h
            floating_worst = unrealized(pos, worst_px if hit is None else hit[1])
            eq_worst = st.balance + floating_worst
            if hit is not None:
                reason, px = hit
                if reason in ("stop", "target") and exit_slip:  # stop / take-profit market orders
                    px -= _sign(pos.side) * px * exit_slip
                _close_qty(st, pos.qty, px, exit_fee, ms=int(bars.open_time[i]))
                _finish_trade(st, bars, i, reason, int(bars.close_time[i]), None)
                exited = True
        else:
            floating_worst = 0.0
            eq_worst = st.balance
        if hook is not None:
            hook(st, i)
            if st.position is not None:  # a position opened or changed inside this bar
                fw = unrealized(st.position, low if st.position.side == "long" else h)
                floating_worst = min(floating_worst, fw)
                eq_worst = min(eq_worst, st.balance + fw)
        mark = BarMark(
            bar=i,
            open_ms=int(bars.open_time[i]),
            close_ms=int(bars.close_time[i]),
            balance=st.balance,
            equity_close=equity(st, c),
            equity_worst=eq_worst,
            floating_worst=floating_worst,
            in_position=st.position is not None or exited,
        )
        prev = st.marks[-1] if st.marks else None
        if chunk_ms and prev is not None and prev.open_ms // chunk_ms == mark.open_ms // chunk_ms:
            st.marks[-1] = mark.model_copy(
                update={
                    "open_ms": prev.open_ms,
                    "equity_worst": min(prev.equity_worst, mark.equity_worst),
                    "floating_worst": min(prev.floating_worst, mark.floating_worst),
                    "in_position": prev.in_position or mark.in_position,
                }
            )
        else:
            st.marks.append(mark)
        st.bar = i
        if rs is not None and st.live is not None and tz is not None and off is not None:
            day = trading_day(_dt(int(bars.close_time[i])), tz, off).toordinal()
            st.live = live_update(
                rs,
                st.live,
                bar=i,
                day=day,
                balance=mark.balance,
                equity_close=mark.equity_close,
                equity_worst=mark.equity_worst,
                floating_worst=mark.floating_worst,
                weekend_open=mark.in_position and _weekend(int(bars.open_time[i])),
            )
            if st.live.breach is not None:
                br = st.live.breach
                emit(
                    st,
                    "risk_breach",
                    {"rule": br.rule, "value_pct": br.value_pct, "limit": br.limit},
                )
                if st.position is not None:  # firms close everything on a hard breach
                    _close_qty(
                        st,
                        st.position.qty,
                        low if st.position.side == "long" else h,
                        exit_fee,
                        ms=int(bars.open_time[i]),
                    )
                    _finish_trade(st, bars, i, "manual", int(bars.close_time[i]), None)
                st.status = "breached"
                st.dp = None
                return
        if exited and not free and i < st.spec.last_trade_bar:
            st.dp = DPState(k=None, trigger="post_outcome", bar=i)
            return


def decide(
    st: SimState,
    bars: Bars,
    ctx: MarketContext,
    d: DecisionIn,
    now_ms: int,
    rs: RuleSet | None = None,
) -> SimState:
    """Apply one decision at the current DP and advance to the next DP (or the end)."""
    if st.mode != "guided":
        raise SimError("free-play sessions take orders, not decisions")
    if st.status != "active" or st.dp is None:
        raise SimError("this session has ended")
    if d.action not in allowed_actions(st):
        raise SimError(f"{d.action} is not available now")
    if d.stop_atr_mult is not None and d.stop_atr_mult not in rules.SIM_STOP_OPTIONS:
        raise SimError("stop must be 0.5, 1, 2 or 3 x ATR")
    if d.target_r is not None and d.stop_atr_mult is None:
        raise SimError("a target needs a stop")
    st = st.model_copy(deep=True)
    st.now_ms = int(bars.close_time[st.bar])
    dp = st.dp
    assert dp is not None
    b = st.bar
    before, context = snapshot(st, bars, ctx)
    dec_id = f"{st.run_id[:8]}-d{len(st.decisions) + 1:03d}"
    execution = _execute(st, bars, ctx, d, dec_id)
    pos_after = st.position
    intent = Intent(
        reason_tag=d.reason_tag,
        confidence_1to5=d.confidence_1to5,
        # D-038: a moved stop is recorded too, so loosening can be measured
        planned_stop=pos_after.stop
        if pos_after and (d.action.startswith("ENTER") or d.action == "MOVE_STOP")
        else None,
        planned_target=pos_after.target if pos_after and d.action.startswith("ENTER") else None,
    )
    event = DecisionEvent(
        event_id=dec_id,
        session_id=st.run_id,
        seq=len(st.decisions),
        origin="simulated",
        scenario_id=st.spec.scenario_id,
        dp_index=st.dp_count,
        trigger=dp.trigger,
        as_of=_dt(int(bars.close_time[b])),
        wall_clock_at=_dt(now_ms),
        decision_latency_ms=max(0, now_ms - dp.shown_at_ms) if dp.shown_at_ms else None,
        action=d.action,
        symbol=bars.symbol,
        size_pct_equity=d.size_pct_equity,
        stop_atr_mult=d.stop_atr_mult,
        target_r=d.target_r,
        reduce_fraction=d.reduce_fraction,
        intent=intent,
        state_before=before,
        context=context,
        execution=execution,
    )
    return _after_decision(st, bars, rs, event, dp)


def snapshot(st: SimState, bars: Bars, ctx: MarketContext) -> tuple[StateBefore, DecisionContext]:
    """State and hidden context at the current bar's close, before any action there."""
    b = st.bar
    close = float(bars.close[b])
    pos = st.position
    a = float(ctx.atr[b]) if np.isfinite(ctx.atr[b]) else None
    move = ctx.move_atr(bars.close, b, rules.SIM_CHASE_BARS)
    adverse = None
    back = rules.SIM_SHOCK_BARS * ctx.scale
    if pos is not None and a and b >= back:
        adverse = _sign(pos.side) * (bars.close[b - back] - close) / a
    sq = ctx.setup_quality[b]
    eq = equity(st, close)
    before = StateBefore(
        position=PositionState(
            side=pos.side if pos else None,
            qty=pos.qty if pos else 0.0,
            avg_entry=pos.avg_entry if pos else None,
            unrealized_pct=(100 * unrealized(pos, close) / eq) if pos and eq else 0.0,
            bars_held=(b - pos.opened_bar + 1) if pos else 0,
            stop=pos.stop if pos else None,
        ),
        equity=eq,
        streak=StreakState(losses=st.losses, wins=st.wins),
        last_outcome=LastOutcome(
            type=st.last_outcome,
            dps_ago=(st.dp_count - st.last_outcome_dp) if st.last_outcome_dp is not None else None,
        ),
    )
    context = DecisionContext(
        setup_quality=float(sq) if np.isfinite(sq) else None,
        volatility_regime=ctx.vol_regime[b],
        snapshot_hash=snapshot_hash(visible(bars, int(bars.close_time[b]))),
        atr=a,
        move_atr=move,
        adverse_atr=float(adverse) if adverse is not None else None,
    )
    return before, context


def _after_decision(
    st: SimState, bars: Bars, rs: RuleSet | None, event: DecisionEvent, dp: DPState
) -> SimState:
    st.decisions.append(event)
    st.dp_count += 1
    if dp.trigger == "scheduled":
        st.next_k = (dp.k or 0) + 1
    st.dp = None

    # advance to the next scheduled DP, or to the end of the trading window
    if st.next_k < st.spec.n_dps:
        _advance(st, bars, rs, st.spec.dp_bar(st.next_k))
        if st.status == "active" and st.dp is None:
            st.dp = DPState(k=st.next_k, trigger="scheduled", bar=st.bar)
    else:
        _advance(st, bars, rs, st.spec.last_trade_bar)
        if st.status == "active" and st.dp is None:
            if st.position is not None:
                end = st.spec.last_trade_bar
                _close_qty(st, st.position.qty, float(bars.close[end]))
                _finish_trade(
                    st, bars, end, "forced_end", int(bars.close_time[end]), None, forced=True
                )
            st.status = "finished"
    return st


def end_now(st: SimState, bars: Bars) -> SimState:
    """Finish early: close any open position at the current bar's close (forced)."""
    st = st.model_copy(deep=True)
    st.now_ms = int(bars.close_time[st.bar])
    if st.position is not None:
        _close_qty(st, st.position.qty, float(bars.close[st.bar]))
        _finish_trade(
            st, bars, st.bar, "forced_end", int(bars.close_time[st.bar]), None, forced=True
        )
    if st.status == "active":
        st.status = "finished"
    st.dp = None
    return st
