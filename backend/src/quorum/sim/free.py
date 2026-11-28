"""Free-play replay trading (D-029, parity D-030 / SIM_SPEC.md, backtesting D-031, STE-1 D-032).

Binance USD-M one-way mode on replayed candles:
- one position; Buy adds to a long or reduces a short, Sell the reverse; past the size it flips;
- Market fills at the close of the last visible candle plus adverse slippage (taker fee);
- Limit (GTC) and Stop-Market rest and fill inside later candles: limit on touch at its price or a
  better open (maker fee, no slippage), stop at its trigger or a worse open, plus slippage (taker);
- position TP / SL close the whole position; TP / SL attached to an entry start the next candle;
- reduce-only orders never open or flip; when the position closes they are cancelled;
- cross margin: total notional / leverage must stay within equity;
- funding settles on the open position at each funding time (long pays when the rate is positive).

Every order has a lifecycle record (NEW, ACCEPTED, FILLED, CANCELLED, REJECTED, EXPIRED);
a repeated `client_order_id` returns the state unchanged. Fills, fees, PnL and funding are queued
as session events and ledger entries in the state's outbox; the API writes them append-only
(D-032). Every fill and TP/SL change is also a `user_initiated` DecisionEvent; observation
snapshots every `dp_every` candles become `scheduled` events at the end (D-029).
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from quorum import rules
from quorum.market.bars import Bars
from quorum.schemas.canonical import Action, DecisionEvent, Execution, Intent
from quorum.schemas.prop import RuleSet
from quorum.sim.engine import (
    ObsPoint,
    OrderRecord,
    OrderStatus,
    OrderTransition,
    PendingOrder,
    Position,
    PositionFill,
    SimError,
    SimState,
    _advance,
    _close_qty,
    _dt,
    _finish_trade,
    _sign,
    book,
    emit,
    equity,
    snapshot,
)
from quorum.sim.scenario import MarketContext

EPS = 1e-12
Side = Literal["buy", "sell"]
Funding = dict[int, float]  # funding time (ms) -> rate


class OrderRejectedError(SimError):
    """An order failed validation; `state` holds the REJECTED record to persist (D-032)."""

    def __init__(self, message: str, state: SimState) -> None:
        super().__init__(message)
        self.state = state


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    side: Literal["buy", "sell"]
    type: Literal["market", "limit", "stop_market"] = "market"
    qty: float | None = Field(default=None, gt=0)  # coin quantity, or give `notional`
    notional: float | None = Field(default=None, gt=0)  # USDT value at the order price
    price: float | None = Field(default=None, gt=0)  # limit price / stop trigger
    reduce_only: bool = False
    stop_price: float | None = Field(default=None, gt=0)  # attached SL (entry orders)
    target_price: float | None = Field(default=None, gt=0)  # attached TP (entry orders)
    reason_tag: str | None = Field(default=None, max_length=40)
    confidence_1to5: int | None = Field(default=None, ge=1, le=5)
    client_order_id: str | None = Field(default=None, max_length=64)  # idempotency key


class TpSlIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    stop_price: float | None = Field(default=None, gt=0)  # None removes the SL
    target_price: float | None = Field(default=None, gt=0)  # None removes the TP


class ModifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    price: float | None = Field(default=None, gt=0)
    qty: float | None = Field(default=None, gt=0)


# --- instrument precision (D-032) ------------------------------------------------------------


def instrument(st: SimState) -> dict[str, float]:
    return rules.SIM_INSTRUMENTS.get(
        st.spec.symbol, {"tick": 0.01, "step": 0.001, "min_qty": 0.001}
    )


def round_qty(st: SimState, qty: float) -> float:
    """Down to the quantity step (an order never grows by rounding)."""
    step = instrument(st)["step"]
    return round(math.floor(qty / step + 1e-9) * step, 10)


def round_price(st: SimState, price: float) -> float:
    tick = instrument(st)["tick"]
    return round(round(price / tick) * tick, 10)


# --- helpers -------------------------------------------------------------------------------


def maint_rate(st: SimState) -> float:
    return rules.SIM_MAINT_RATE.get(st.spec.symbol, rules.SIM_MAINT_MARGIN)


def max_leverage(rs: RuleSet | None) -> float:
    cap = float(rules.SIM_MAX_LEVERAGE)
    if rs is not None and rs.limits.max_leverage is not None:
        cap = min(cap, rs.limits.max_leverage)
    return cap


def liquidation_price(st: SimState) -> float | None:
    pos = st.position
    if pos is None or pos.qty <= EPS:
        return None
    maint = maint_rate(st) * pos.qty * pos.avg_entry
    px = pos.avg_entry + _sign(pos.side) * (maint - st.balance) / pos.qty
    return px if px > 0 else None


def in_window(st: SimState) -> bool:
    return st.status == "active" and st.bar < st.spec.last_trade_bar


def observe(st: SimState, bars: Bars, ctx: MarketContext) -> None:
    """Record the observation snapshot for the current bar if it is a scheduled one (mutates)."""
    off = st.bar - (st.spec.warmup_bars - 1)
    if off < 0 or off % st.spec.dp_every:
        return
    k = off // st.spec.dp_every
    if k >= st.spec.n_dps or any(o.k == k for o in st.obs):
        return
    before, context = snapshot(st, bars, ctx)
    st.obs.append(ObsPoint(k=k, bar=st.bar, state_before=before, context=context))


def _check_levels(side: str, ref: float, stop: float | None, target: float | None) -> None:
    s = _sign(side)
    if stop is not None and s * (ref - stop) <= 0:
        raise SimError(
            "stop loss must be below the price for a long"
            if s > 0
            else "stop loss must be above the price for a short"
        )
    if target is not None and s * (target - ref) <= 0:
        raise SimError(
            "take profit must be above the price for a long"
            if s > 0
            else "take profit must be below the price for a short"
        )


def _record(
    st: SimState,
    rec: OrderRecord,
    status: OrderStatus,
    reason: str | None = None,
    extra: dict[str, object] | None = None,
) -> None:
    rec.status = status
    rec.history.append(OrderTransition(status=status, at_ms=st.now_ms, reason=reason))
    emit(
        st,
        f"order_{status.lower()}",
        {
            "order_id": rec.id,
            "client_order_id": rec.client_order_id,
            "side": rec.side,
            "type": rec.type,
            "qty": rec.qty,
            "price": rec.price,
            "reduce_only": rec.reduce_only,
            **({"reason": reason} if reason else {}),
            **(extra or {}),
        },
    )


def _log(st: SimState, order_id: str) -> OrderRecord | None:
    return next((r for r in st.order_log if r.id == order_id), None)


def _event(
    st: SimState,
    bars: Bars,
    ctx: MarketContext,
    action: Action,
    at_bar: int,
    execution: Execution,
    *,
    intent: Intent | None = None,
    now_ms: int | None = None,
    reduce: int | None = None,
) -> str:
    """Append a user_initiated decision event (state snapshot taken before the change)."""
    before, context = snapshot(st, bars, ctx)
    dec_id = f"{st.run_id[:8]}-d{len(st.decisions) + 1:03d}"
    st.decisions.append(
        DecisionEvent(
            event_id=dec_id,
            session_id=st.run_id,
            seq=len(st.decisions),
            origin="simulated",
            scenario_id=st.spec.scenario_id,
            trigger="user_initiated",
            as_of=_dt(int(bars.close_time[at_bar])),
            wall_clock_at=_dt(now_ms) if now_ms is not None else None,
            action=action,
            symbol=st.spec.symbol,
            reduce_fraction=reduce if reduce in (25, 50, 75) else None,
            intent=intent or Intent(),
            state_before=before,
            context=context,
            execution=execution,
        )
    )
    return dec_id


# --- fills (shared by market and resting orders) ----------------------------------------------


def _fill(
    st: SimState,
    bars: Bars,
    ctx: MarketContext,
    *,
    side: Side,
    qty: float,
    price: float,
    reference: float,
    fee_rate: float,
    at_bar: int,
    reduce_only: bool,
    stop: float | None,
    target: float | None,
    intent: Intent,
    now_ms: int | None,
    order_id: str,
) -> None:
    """Apply one fill in one-way mode: open, add, reduce, close or flip. Mutates st."""
    at_ms = int(bars.close_time[at_bar])
    slip = abs(price - reference)
    pos = st.position
    s = 1.0 if side == "buy" else -1.0

    def ex(fee: float) -> Execution:
        return Execution(
            fill_price=price,
            fee=fee,
            result="filled",
            reference_price=reference,
            slippage=slip,
            order_id=order_id,
        )

    if pos is not None and _sign(pos.side) != s:  # reduces (and maybe flips)
        closing = min(qty, pos.qty)
        full = closing >= pos.qty - EPS
        fee = fee_rate * closing * price
        dec = _event(
            st,
            bars,
            ctx,
            "EXIT" if full else "REDUCE",
            at_bar,
            ex(fee),
            intent=intent,
            now_ms=now_ms,
            reduce=None if full else round(100 * closing / pos.qty),
        )
        emit(
            st,
            "fill",
            {
                "order_id": order_id,
                "side": side,
                "qty": closing,
                "price": price,
                "reference_price": reference,
                "slippage": slip,
                "fee": fee,
                "effect": "close" if full else "reduce",
            },
        )
        _close_qty(st, closing, price, fee_rate, ms=at_ms)
        if full:
            _finish_trade(st, bars, at_bar, "manual", at_ms, dec)
            st.orders = [o for o in st.orders if not o.reduce_only]  # S17
        rest = qty - closing
        if rest <= EPS or reduce_only:
            return
        qty, pos = rest, None  # S03: the remainder opens the other side
    if reduce_only:
        return
    fee = fee_rate * qty * price
    if pos is None:
        new_side: Literal["long", "short"] = "long" if s > 0 else "short"
        dec = _event(
            st,
            bars,
            ctx,
            "ENTER_LONG" if s > 0 else "ENTER_SHORT",
            at_bar,
            ex(fee),
            intent=intent.model_copy(update={"planned_stop": stop, "planned_target": target}),
            now_ms=now_ms,
        )
        eq_open = equity(st, price)
        st.balance -= fee
        book(st, "fee", -fee, dec)
        st.position = Position(
            side=new_side,
            qty=qty,
            avg_entry=price,
            first_entry=price,
            max_qty=qty,
            stop=stop,
            target=target,
            init_stop=stop,
            init_risk=abs(price - stop) * qty if stop is not None else None,
            opened_bar=at_bar,
            opened_ms=at_ms,
            equity_at_open=eq_open,
            fees=fee,
            best_price=price,
            entry_decision_id=dec,
            tpsl_from_bar=at_bar + 1,  # S16
            fills=[PositionFill(ms=at_ms, effect="open", qty=qty, price=price, fee=fee)],
        )
        emit(
            st,
            "fill",
            {
                "order_id": order_id,
                "side": side,
                "qty": qty,
                "price": price,
                "reference_price": reference,
                "slippage": slip,
                "fee": fee,
                "effect": "open",
            },
        )
        emit(
            st,
            "position_opened",
            {"side": new_side, "qty": qty, "entry": price, "stop": stop, "target": target},
        )
        return
    dec = _event(st, bars, ctx, "ADD", at_bar, ex(fee), intent=intent, now_ms=now_ms)
    underwater = _sign(pos.side) * (price - pos.avg_entry) < 0
    st.balance -= fee
    book(st, "fee", -fee, dec)
    pos.avg_entry = (pos.avg_entry * pos.qty + price * qty) / (pos.qty + qty)
    pos.qty += qty
    pos.max_qty = max(pos.max_qty, pos.qty)
    pos.adds += 1
    pos.adds_underwater += int(underwater)
    pos.fees += fee
    pos.fills.append(PositionFill(ms=at_ms, effect="add", qty=qty, price=price, fee=fee))
    emit(
        st,
        "fill",
        {
            "order_id": order_id,
            "side": side,
            "qty": qty,
            "price": price,
            "reference_price": reference,
            "slippage": slip,
            "fee": fee,
            "effect": "add",
        },
    )


def _margin_ok(
    st: SimState, side: Side, qty: float, price: float, mark: float | None = None
) -> bool:
    """Notional at the order price / leverage must fit in equity valued at the current price."""
    cur = 0.0 if st.position is None else _sign(st.position.side) * st.position.qty
    after = abs(cur + (qty if side == "buy" else -qty))
    if after <= abs(cur) + EPS:  # reduces exposure: always allowed
        return True
    return after * price / st.leverage <= equity(st, price if mark is None else mark) + EPS


def _slipped(st: SimState, side: Side, price: float) -> float:
    """Adverse slippage for market and stop fills (D-032); not rounded to the tick."""
    return price * (1 + st.slippage) if side == "buy" else price * (1 - st.slippage)


# --- practice risk limits (D-033) ------------------------------------------------------------


DAY_MS = 86_400_000


def trades_today(st: SimState) -> int:
    """Entries filled on the current UTC day of replay time."""
    day = st.now_ms // DAY_MS
    return sum(
        1
        for d in st.decisions
        if d.trigger == "user_initiated"
        and d.action in ("ENTER_LONG", "ENTER_SHORT")
        and d.execution.result == "filled"
        and int(d.as_of.timestamp() * 1000) // DAY_MS == day
    )


def _check_limits(st: SimState, side: Side, qty: float, price: float, stop: float | None) -> None:
    """Refuse an order that would break a practice limit (only orders adding exposure)."""
    lim = st.risk_limits
    pos = st.position
    cur = 0.0 if pos is None else _sign(pos.side) * pos.qty
    after = cur + (qty if side == "buy" else -qty)
    if abs(after) <= abs(cur) + EPS and (cur == 0 or after * cur >= 0):
        return  # only reduces
    opening = pos is None or after * cur < 0  # a new position (or a flip)
    new_qty = abs(after)
    if lim.max_notional is not None and new_qty * price > lim.max_notional + 1e-9:
        raise SimError(
            f"position would be {new_qty * price:,.0f} USDT, above your limit of "
            f"{lim.max_notional:,.0f}"
        )
    if (
        lim.max_trades_per_day is not None
        and opening
        and trades_today(st) >= lim.max_trades_per_day
    ):
        raise SimError(f"trade limit reached for today ({lim.max_trades_per_day})")
    if lim.max_risk_pct is not None:
        if opening:
            if stop is None:
                raise SimError("your risk limit needs a stop loss on every entry")
            risk = abs(price - stop) * new_qty
        else:
            assert pos is not None
            if pos.stop is None:
                raise SimError("your risk limit needs a stop loss before adding")
            avg = (pos.avg_entry * pos.qty + price * qty) / (pos.qty + qty)
            risk = abs(avg - pos.stop) * new_qty
        eq = equity(st, price)
        pct = 100 * risk / eq if eq > 0 else float("inf")
        if pct > lim.max_risk_pct + 1e-9:
            raise SimError(
                f"risk would be {pct:.2f}% of equity, above your limit of {lim.max_risk_pct:g}%"
            )


# --- order preview (D-033) ---------------------------------------------------------------------


class OrderPreview(BaseModel):
    """What an order would do, computed by dry-running it on a copy (nothing is stored)."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    ok: bool
    reason: str | None
    qty: float | None
    reference_price: float | None
    notional: float | None
    fee: float | None
    margin: float | None
    liquidation_price: float | None  # of the position after the fill
    risk_amount: float | None  # to the stop, when one is given
    risk_pct: float | None
    fills_now: bool


def _liq_after(st: SimState, side: Side, qty: float, price: float, fee: float) -> float | None:
    pos = st.position
    cur = 0.0 if pos is None else _sign(pos.side) * pos.qty
    after = cur + (qty if side == "buy" else -qty)
    if abs(after) <= EPS:
        return None
    bal = st.balance - fee
    if pos is None or after * cur < 0:
        avg = price
        if pos is not None:  # the flip realizes the old position first
            bal += _sign(pos.side) * pos.qty * (price - pos.avg_entry)
    elif abs(after) > abs(cur):
        avg = (pos.avg_entry * pos.qty + price * qty) / (pos.qty + qty)
    else:
        avg = pos.avg_entry
        bal += _sign(pos.side) * qty * (price - pos.avg_entry)
    q = abs(after)
    s_ = 1.0 if after > 0 else -1.0
    px = avg + s_ * (maint_rate(st) * q * avg - bal) / q
    return px if px > 0 else None


def preview_order(st: SimState, bars: Bars, ctx: MarketContext, o: OrderIn) -> OrderPreview:
    dry = o.model_copy(update={"client_order_id": None})
    try:
        after = place_order(st, bars, ctx, dry, now_ms=0)
    except SimError as exc:
        return OrderPreview(
            ok=False,
            reason=str(exc),
            qty=None,
            reference_price=None,
            notional=None,
            fee=None,
            margin=None,
            liquidation_price=None,
            risk_amount=None,
            risk_pct=None,
            fills_now=False,
        )
    rec = after.order_log[-1]
    filled = rec.status == "FILLED"
    last = float(bars.close[st.bar])
    price = last if (o.type == "market" or rec.price is None) else rec.price
    fill_px = (
        next(
            (
                d.execution.fill_price
                for d in reversed(after.decisions)
                if d.execution.order_id == rec.id
            ),
            None,
        )
        if filled
        else None
    ) or price
    notional = rec.qty * fill_px
    rate = rules.SIM_MAKER_FEE if (o.type == "limit" and not filled) else rules.SIM_TAKER_FEE
    fee = rate * notional
    stop = round_price(st, o.stop_price) if o.stop_price is not None else None
    risk = abs(fill_px - stop) * rec.qty if stop is not None else None
    eq = equity(st, last)
    return OrderPreview(
        ok=True,
        reason=None,
        qty=rec.qty,
        reference_price=price,
        notional=notional,
        fee=fee,
        margin=notional / st.leverage,
        liquidation_price=liquidation_price(after)
        if filled
        else _liq_after(st, o.side, rec.qty, fill_px, fee),
        risk_amount=risk,
        risk_pct=100 * risk / eq if risk is not None and eq > 0 else None,
        fills_now=filled,
    )


# --- user actions ---------------------------------------------------------------------------


def _start(st: SimState, bars: Bars, ctx: MarketContext) -> SimState:
    if st.mode != "free":
        raise SimError("guided sessions take decisions, not orders")
    if not in_window(st):
        raise SimError("this session has ended")
    st = st.model_copy(deep=True)
    st.now_ms = int(bars.close_time[st.bar])
    observe(st, bars, ctx)  # the snapshot is the state before this action
    return st


def place_order(st: SimState, bars: Bars, ctx: MarketContext, o: OrderIn, now_ms: int) -> SimState:
    if o.client_order_id and o.client_order_id in st.client_ids:
        return st  # idempotent repeat: same state, no second order
    st = _start(st, bars, ctx)
    st.order_seq += 1
    rec = OrderRecord(
        id=f"o{st.order_seq}",
        client_order_id=o.client_order_id,
        side=o.side,
        type=o.type,
        qty=o.qty or 0.0,
        price=o.price,
        reduce_only=o.reduce_only,
    )
    st.order_log.append(rec)
    if o.client_order_id:
        st.client_ids[o.client_order_id] = rec.id
    _record(st, rec, "NEW", extra={"notional": o.notional} if o.notional else None)
    try:
        _place(st, bars, ctx, o, rec, now_ms)
    except OrderRejectedError:
        raise
    except SimError as exc:
        _record(st, rec, "REJECTED", str(exc))
        raise OrderRejectedError(str(exc), st) from exc
    return st


def _place(
    st: SimState, bars: Bars, ctx: MarketContext, o: OrderIn, rec: OrderRecord, now_ms: int
) -> None:
    b = st.bar
    last = float(bars.close[b])
    price = round_price(st, o.price) if o.price is not None else None
    ref = price if (o.type != "market" and price is not None) else last
    if o.qty is not None:
        qty = round_qty(st, o.qty)
    elif o.notional is not None:
        qty = round_qty(st, o.notional / ref)
    else:
        raise SimError("enter a size")
    if qty < instrument(st)["min_qty"]:
        raise SimError(f"size is below the minimum of {instrument(st)['min_qty']:g}")
    rec.qty, rec.price = qty, price
    pos = st.position
    reduces = pos is not None and (pos.side == "long") != (o.side == "buy")
    if o.reduce_only:
        if not reduces:
            raise SimError("reduce-only order has no position to reduce")
        assert pos is not None
        if qty > pos.qty * (1 + 1e-9):
            raise SimError("reduce-only order is larger than the position")  # S04
    flips = reduces and pos is not None and qty > pos.qty * (1 + 1e-9)
    stop = round_price(st, o.stop_price) if o.stop_price is not None else None
    target = round_price(st, o.target_price) if o.target_price is not None else None
    if (not reduces or flips) and (stop is not None or target is not None):
        _check_levels("long" if o.side == "buy" else "short", ref, stop, target)
    intent = Intent(reason_tag=o.reason_tag, confidence_1to5=o.confidence_1to5)

    if o.type != "market":
        if price is None:
            raise SimError("enter a price")
        up = o.side == "buy"
        if o.type == "stop_market" and (price <= last if up else price >= last):
            raise SimError("a buy stop must be above the price, a sell stop below it")
        marketable = o.type == "limit" and (price >= last if up else price <= last)
        if not marketable:
            if not o.reduce_only and not _margin_ok(st, o.side, qty, price, mark=last):
                raise SimError("insufficient margin")  # S19
            if not o.reduce_only:
                _check_limits(st, o.side, qty, price, stop)
            st.orders.append(
                PendingOrder(
                    id=rec.id,
                    side=o.side,
                    type=o.type,
                    price=price,
                    qty=qty,
                    reduce_only=o.reduce_only,
                    stop_price=stop,
                    target_price=target,
                    created_bar=b,
                    reason_tag=o.reason_tag,
                    confidence_1to5=o.confidence_1to5,
                )
            )
            _record(st, rec, "ACCEPTED")
            return
    # market, or a limit that would fill at once (taker, at the current price, with slippage)
    fill = _slipped(st, o.side, last)
    if not _margin_ok(st, o.side, qty, fill):
        raise SimError("insufficient margin")
    if not o.reduce_only:
        _check_limits(st, o.side, qty, fill, stop)
    _record(st, rec, "ACCEPTED")
    _fill(
        st,
        bars,
        ctx,
        side=o.side,
        qty=qty,
        price=fill,
        reference=last,
        fee_rate=rules.SIM_TAKER_FEE,
        at_bar=b,
        reduce_only=o.reduce_only,
        stop=stop,
        target=target,
        intent=intent,
        now_ms=now_ms,
        order_id=rec.id,
    )
    _record(st, rec, "FILLED")


def close_position(st: SimState, bars: Bars, ctx: MarketContext, pct: int, now_ms: int) -> SimState:
    if st.position is None:
        raise SimError("no open position")
    if pct not in (25, 50, 75, 100):
        raise SimError("close 25, 50, 75 or 100%")
    pos = st.position
    qty = pos.qty if pct == 100 else round_qty(st, pos.qty * pct / 100)
    side: Side = "sell" if pos.side == "long" else "buy"
    return place_order(st, bars, ctx, OrderIn(side=side, qty=qty, reduce_only=True), now_ms)


def set_tpsl(st: SimState, bars: Bars, ctx: MarketContext, t: TpSlIn, now_ms: int) -> SimState:
    st = _start(st, bars, ctx)
    pos = st.position
    if pos is None:
        raise SimError("no open position")
    stop = round_price(st, t.stop_price) if t.stop_price is not None else None
    target = round_price(st, t.target_price) if t.target_price is not None else None
    _check_levels(pos.side, float(bars.close[st.bar]), stop, target)  # S12, S13
    _event(
        st,
        bars,
        ctx,
        "MOVE_STOP",
        st.bar,
        Execution(result="filled"),
        intent=Intent(planned_stop=stop, planned_target=target),
        now_ms=now_ms,
    )
    emit(
        st,
        "tpsl_set",
        {"stop": stop, "target": target, "previous_stop": pos.stop, "previous_target": pos.target},
    )
    pos.stop, pos.target = stop, target
    if pos.init_stop is None and stop is not None:  # the first stop defines 1R
        pos.init_stop = stop
        pos.init_risk = abs(pos.avg_entry - stop) * pos.qty
    return st


def cancel_order(st: SimState, order_id: str) -> SimState:
    if st.status != "active":
        raise SimError("this session has ended")
    if not any(o.id == order_id for o in st.orders):
        raise SimError("no such open order")
    st = st.model_copy(deep=True)
    st.orders = [o for o in st.orders if o.id != order_id]  # S14
    rec = _log(st, order_id)
    if rec is not None:
        _record(st, rec, "CANCELLED", "cancelled by the trader")
    return st


def modify_order(st: SimState, bars: Bars, order_id: str, m: ModifyIn) -> SimState:
    if st.status != "active":
        raise SimError("this session has ended")
    st = st.model_copy(deep=True)
    st.now_ms = int(bars.close_time[st.bar])
    o = next((x for x in st.orders if x.id == order_id), None)
    if o is None:
        raise SimError("no such open order")
    last = float(bars.close[st.bar])
    price = round_price(st, m.price) if m.price is not None else o.price
    up = o.side == "buy"
    if o.type == "stop_market" and (price <= last if up else price >= last):
        raise SimError("a buy stop must be above the price, a sell stop below it")
    if o.type == "limit" and (price >= last if up else price <= last):
        raise SimError("that limit price would fill now: use a market order")
    qty = round_qty(st, m.qty) if m.qty is not None else o.qty
    if qty < instrument(st)["min_qty"]:
        raise SimError(f"size is below the minimum of {instrument(st)['min_qty']:g}")
    emit(
        st,
        "order_modified",
        {
            "order_id": o.id,
            "price": price,
            "qty": qty,
            "previous_price": o.price,
            "previous_qty": o.qty,
        },
    )
    o.price, o.qty = price, qty
    rec = _log(st, order_id)
    if rec is not None:
        rec.price, rec.qty = price, qty
    return st


def set_leverage(st: SimState, bars: Bars, lev: float, rs: RuleSet | None) -> SimState:
    cap = max_leverage(rs)
    if not 1 <= lev <= cap:
        raise SimError(f"leverage must be between 1x and {cap:g}x")
    st = st.model_copy(deep=True)
    st.now_ms = int(bars.close_time[st.bar])
    last = float(bars.close[st.bar])
    if st.position is not None and st.position.qty * last / lev > equity(st, last) + EPS:
        raise SimError("not enough margin for that leverage with the open position")
    emit(st, "leverage_changed", {"leverage": lev, "previous": st.leverage})
    st.leverage = lev
    return st


# --- the market moves -------------------------------------------------------------------------


def _fill_price(o: PendingOrder, op: float, hi: float, lo: float) -> float | None:
    buy = o.side == "buy"
    if o.type == "limit":
        if buy and lo <= o.price:
            return min(o.price, op)  # better on a gap down (S06)
        if not buy and hi >= o.price:
            return max(o.price, op)
        return None
    if buy and hi >= o.price:
        return max(o.price, op)  # worse on a gap up (S09)
    if not buy and lo <= o.price:
        return min(o.price, op)
    return None


def _funding(st: SimState, bars: Bars, i: int, funding: Funding) -> None:
    """Settle funding on the position open at a funding time (D-032)."""
    rate = funding.get(int(bars.open_time[i]))
    pos = st.position
    if rate is None or pos is None:
        return
    px = float(bars.open[i])
    pay = -_sign(pos.side) * pos.qty * px * rate  # long pays when the rate is positive
    st.balance += pay
    pos.funding += pay
    book(st, "funding", pay, pos.entry_decision_id)
    emit(
        st,
        "funding_settled",
        {"rate": rate, "price": px, "qty": pos.qty, "side": pos.side, "amount": pay},
    )


def _pending(st: SimState, bars: Bars, ctx: MarketContext, i: int, funding: Funding) -> None:
    """Funding, then resting orders touched in bar i, nearest to the open first (hook)."""
    _funding(st, bars, i, funding)
    op, hi, lo = float(bars.open[i]), float(bars.high[i]), float(bars.low[i])
    for o in sorted(st.orders, key=lambda x: abs(x.price - op)):
        if o not in st.orders or o.created_bar >= i:
            continue
        px = _fill_price(o, op, hi, lo)
        if px is None:
            continue
        st.orders.remove(o)
        rec = _log(st, o.id)
        pos = st.position
        qty = o.qty
        if o.reduce_only:
            if pos is None or (pos.side == "long") == (o.side == "buy"):
                if rec is not None:
                    _record(st, rec, "CANCELLED", "nothing left to reduce")
                continue
            qty = min(qty, pos.qty)
        elif not _margin_ok(st, o.side, qty, px):
            if rec is not None:
                _record(st, rec, "CANCELLED", "insufficient margin when triggered")
            continue
        else:
            try:
                _check_limits(st, o.side, qty, px, o.stop_price)
            except SimError as exc:
                if rec is not None:
                    _record(st, rec, "CANCELLED", f"{exc} (when triggered)")
                continue
        fill = px if o.type == "limit" else _slipped(st, o.side, px)
        _fill(
            st,
            bars,
            ctx,
            side=o.side,
            qty=qty,
            price=fill,
            reference=px,
            fee_rate=rules.SIM_MAKER_FEE if o.type == "limit" else rules.SIM_TAKER_FEE,
            at_bar=i,
            reduce_only=o.reduce_only,
            stop=o.stop_price,
            target=o.target_price,
            intent=Intent(reason_tag=o.reason_tag, confidence_1to5=o.confidence_1to5),
            now_ms=None,
            order_id=o.id,
        )
        if rec is not None:
            _record(st, rec, "FILLED")


def _drop_reduce_only(st: SimState, reason: str) -> None:
    for o in [o for o in st.orders if o.reduce_only]:
        rec = _log(st, o.id)
        if rec is not None and rec.status == "ACCEPTED":
            _record(st, rec, "CANCELLED", reason)
    st.orders = [o for o in st.orders if not o.reduce_only]


def _expire_all(st: SimState, reason: str) -> None:
    for o in st.orders:
        rec = _log(st, o.id)
        if rec is not None and rec.status == "ACCEPTED":
            _record(st, rec, "EXPIRED", reason)
    st.orders = []


def advance(
    st: SimState,
    bars: Bars,
    ctx: MarketContext,
    rs: RuleSet | None,
    n: int = 1,
    funding: Funding | None = None,
) -> SimState:
    """Reveal up to n more candles: position exits first, then funding and resting orders."""
    if st.mode != "free":
        raise SimError("guided sessions advance by deciding")
    st = st.model_copy(deep=True)
    rates = funding or {}
    for _ in range(n):
        if st.status != "active":
            break
        observe(st, bars, ctx)
        if st.bar >= st.spec.last_trade_bar:
            _end(st, bars)
            break
        had = st.position is not None
        _advance(
            st,
            bars,
            rs,
            st.bar + 1,
            free=True,
            maint_rate=maint_rate(st),
            hook=lambda s, i: _pending(s, bars, ctx, i, rates),
            exit_fee=rules.SIM_TAKER_FEE,
            chunk_ms=900_000 if st.spec.ctx_scale > 1 else None,  # D-031: marks per 15 min
            exit_slip=st.slippage,
        )
        if had and st.position is None:  # closed by SL / TP / liquidation / breach (S17)
            _drop_reduce_only(st, "position closed")
        if st.status != "active":
            _expire_all(st, "session stopped by a rule breach")
        elif st.bar >= st.spec.last_trade_bar:
            _end(st, bars)
    if st.status == "active":
        observe(st, bars, ctx)
    return st


def _end(st: SimState, bars: Bars) -> None:
    end = st.bar
    st.now_ms = int(bars.close_time[end])
    if st.position is not None:
        _close_qty(st, st.position.qty, float(bars.close[end]), rules.SIM_TAKER_FEE)
        _finish_trade(st, bars, end, "forced_end", int(bars.close_time[end]), None, forced=True)
    _expire_all(st, "replay window ended")
    st.status = "finished"


_PRIORITY: tuple[Action, ...] = ("EXIT", "REDUCE", "ENTER_LONG", "ENTER_SHORT", "ADD", "MOVE_STOP")


def observation_events(st: SimState, bars: Bars) -> list[DecisionEvent]:
    """Turn observation snapshots into scheduled events: the action is what the trader did in
    the `dp_every` candles from that snapshot (D-029)."""
    bar_of = {int(bars.close_time[i]): i for i in range(len(bars))}
    acted: dict[int, set[str]] = {}
    for d in st.decisions:
        if d.trigger != "user_initiated" or d.execution.result != "filled":
            continue
        i = bar_of.get(int(d.as_of.timestamp() * 1000))
        if i is not None:
            acted.setdefault(i, set()).add(d.action)
    out: list[DecisionEvent] = []
    for ob in sorted(st.obs, key=lambda x: x.k):
        seen: set[str] = set()
        for i in range(ob.bar, ob.bar + st.spec.dp_every):
            seen |= acted.get(i, set())
        flat = ob.state_before.position.side is None
        action: Action = next(
            (a for a in _PRIORITY if a in seen), "STAND_ASIDE" if flat else "HOLD"
        )
        out.append(
            DecisionEvent(
                event_id=f"{st.run_id[:8]}-o{ob.k:03d}",
                session_id=st.run_id,
                seq=0,
                origin="simulated",
                scenario_id=st.spec.scenario_id,
                dp_index=ob.k,
                trigger="scheduled",
                as_of=_dt(int(bars.close_time[ob.bar])),
                action=action,
                symbol=st.spec.symbol,
                state_before=ob.state_before,
                context=ob.context,
                field_provenance={"action": "derived"},
            )
        )
    return out
