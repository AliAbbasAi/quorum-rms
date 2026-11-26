"""Free-play replay trading (D-029, parity rules D-030 / docs/SIM_SPEC.md).

Binance USD-M one-way mode on replayed candles:
- one position; Buy adds to a long or reduces a short, Sell the reverse; past the size it flips;
- Market fills at the close of the last visible candle (taker fee);
- Limit (GTC) and Stop-Market rest and fill inside later candles: limit on touch at its price or a
  better open, stop at its trigger or a worse open (gap);
- position TP / SL close the whole position; TP / SL attached to an entry start the next candle;
- reduce-only orders never open or flip; when the position closes they are cancelled;
- cross margin: total notional / leverage must stay within equity.

Every fill and TP/SL change is a `user_initiated` DecisionEvent; observation snapshots every
`dp_every` candles become `scheduled` events at the end (D-029).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from quorum import rules
from quorum.market.bars import Bars
from quorum.schemas.canonical import Action, DecisionEvent, Execution, Intent
from quorum.schemas.prop import RuleSet
from quorum.sim.engine import (
    ObsPoint,
    PendingOrder,
    Position,
    SimError,
    SimState,
    _advance,
    _close_qty,
    _dt,
    _finish_trade,
    _sign,
    equity,
    snapshot,
)
from quorum.sim.scenario import MarketContext

EPS = 1e-12
Side = Literal["buy", "sell"]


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


class TpSlIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    stop_price: float | None = Field(default=None, gt=0)  # None removes the SL
    target_price: float | None = Field(default=None, gt=0)  # None removes the TP


class ModifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    price: float | None = Field(default=None, gt=0)
    qty: float | None = Field(default=None, gt=0)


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
    fee_rate: float,
    at_bar: int,
    reduce_only: bool,
    stop: float | None,
    target: float | None,
    intent: Intent,
    now_ms: int | None,
) -> None:
    """Apply one fill in one-way mode: open, add, reduce, close or flip. Mutates st."""
    at_ms = int(bars.close_time[at_bar])
    pos = st.position
    s = 1.0 if side == "buy" else -1.0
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
            Execution(fill_price=price, fee=fee, result="filled"),
            intent=intent,
            now_ms=now_ms,
            reduce=None if full else round(100 * closing / pos.qty),
        )
        _close_qty(st, closing, price, fee_rate)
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
            Execution(fill_price=price, fee=fee, result="filled"),
            intent=intent.model_copy(update={"planned_stop": stop, "planned_target": target}),
            now_ms=now_ms,
        )
        eq_open = equity(st, price)
        st.balance -= fee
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
        )
        return
    _event(
        st,
        bars,
        ctx,
        "ADD",
        at_bar,
        Execution(fill_price=price, fee=fee, result="filled"),
        intent=intent,
        now_ms=now_ms,
    )
    underwater = _sign(pos.side) * (price - pos.avg_entry) < 0
    st.balance -= fee
    pos.avg_entry = (pos.avg_entry * pos.qty + price * qty) / (pos.qty + qty)
    pos.qty += qty
    pos.max_qty = max(pos.max_qty, pos.qty)
    pos.adds += 1
    pos.adds_underwater += int(underwater)
    pos.fees += fee


def _margin_ok(
    st: SimState, side: Side, qty: float, price: float, mark: float | None = None
) -> bool:
    """Notional at the order price / leverage must fit in equity valued at the current price."""
    cur = 0.0 if st.position is None else _sign(st.position.side) * st.position.qty
    after = abs(cur + (qty if side == "buy" else -qty))
    if after <= abs(cur) + EPS:  # reduces exposure: always allowed
        return True
    return after * price / st.leverage <= equity(st, price if mark is None else mark) + EPS


def _order_qty(o: OrderIn, ref: float) -> float:
    if o.qty is not None:
        return o.qty
    if o.notional is not None:
        return o.notional / ref
    raise SimError("enter a size")


# --- user actions ---------------------------------------------------------------------------


def _start(st: SimState, bars: Bars, ctx: MarketContext) -> SimState:
    if st.mode != "free":
        raise SimError("guided sessions take decisions, not orders")
    if not in_window(st):
        raise SimError("this session has ended")
    st = st.model_copy(deep=True)
    observe(st, bars, ctx)  # the snapshot is the state before this action
    return st


def place_order(st: SimState, bars: Bars, ctx: MarketContext, o: OrderIn, now_ms: int) -> SimState:
    st = _start(st, bars, ctx)
    b = st.bar
    last = float(bars.close[b])
    ref = o.price if (o.type != "market" and o.price is not None) else last
    qty = _order_qty(o, ref)
    pos = st.position
    reduces = pos is not None and (pos.side == "long") != (o.side == "buy")
    if o.reduce_only:
        if not reduces:
            raise SimError("reduce-only order has no position to reduce")
        assert pos is not None
        if qty > pos.qty * (1 + 1e-9):
            raise SimError("reduce-only order is larger than the position")  # S04
    flips = reduces and pos is not None and qty > pos.qty * (1 + 1e-9)
    if (not reduces or flips) and (o.stop_price is not None or o.target_price is not None):
        _check_levels("long" if o.side == "buy" else "short", ref, o.stop_price, o.target_price)
    intent = Intent(reason_tag=o.reason_tag, confidence_1to5=o.confidence_1to5)

    if o.type != "market":
        if o.price is None:
            raise SimError("enter a price")
        up = o.side == "buy"
        if o.type == "stop_market" and (o.price <= last if up else o.price >= last):
            raise SimError("a buy stop must be above the price, a sell stop below it")
        marketable = o.type == "limit" and (o.price >= last if up else o.price <= last)
        if not marketable:
            if not o.reduce_only and not _margin_ok(st, o.side, qty, o.price, mark=last):
                raise SimError("insufficient margin")  # S19
            st.order_seq += 1
            st.orders.append(
                PendingOrder(
                    id=f"o{st.order_seq}",
                    side=o.side,
                    type=o.type,
                    price=o.price,
                    qty=qty,
                    reduce_only=o.reduce_only,
                    stop_price=o.stop_price,
                    target_price=o.target_price,
                    created_bar=b,
                    reason_tag=o.reason_tag,
                    confidence_1to5=o.confidence_1to5,
                )
            )
            return st
    # market, or a limit that would fill at once (taker, at the current price)
    if not _margin_ok(st, o.side, qty, last):
        raise SimError("insufficient margin")
    _fill(
        st,
        bars,
        ctx,
        side=o.side,
        qty=qty,
        price=last,
        fee_rate=rules.SIM_TAKER_FEE,
        at_bar=b,
        reduce_only=o.reduce_only,
        stop=o.stop_price,
        target=o.target_price,
        intent=intent,
        now_ms=now_ms,
    )
    return st


def close_position(st: SimState, bars: Bars, ctx: MarketContext, pct: int, now_ms: int) -> SimState:
    if st.position is None:
        raise SimError("no open position")
    if pct not in (25, 50, 75, 100):
        raise SimError("close 25, 50, 75 or 100%")
    pos = st.position
    qty = pos.qty if pct == 100 else pos.qty * pct / 100
    side: Side = "sell" if pos.side == "long" else "buy"
    return place_order(st, bars, ctx, OrderIn(side=side, qty=qty, reduce_only=True), now_ms)


def set_tpsl(st: SimState, bars: Bars, ctx: MarketContext, t: TpSlIn, now_ms: int) -> SimState:
    st = _start(st, bars, ctx)
    pos = st.position
    if pos is None:
        raise SimError("no open position")
    _check_levels(pos.side, float(bars.close[st.bar]), t.stop_price, t.target_price)  # S12, S13
    _event(
        st,
        bars,
        ctx,
        "MOVE_STOP",
        st.bar,
        Execution(result="filled"),
        intent=Intent(planned_stop=t.stop_price, planned_target=t.target_price),
        now_ms=now_ms,
    )
    pos.stop, pos.target = t.stop_price, t.target_price
    if pos.init_stop is None and t.stop_price is not None:  # the first stop defines 1R
        pos.init_stop = t.stop_price
        pos.init_risk = abs(pos.avg_entry - t.stop_price) * pos.qty
    return st


def cancel_order(st: SimState, order_id: str) -> SimState:
    if st.status != "active":
        raise SimError("this session has ended")
    if not any(o.id == order_id for o in st.orders):
        raise SimError("no such open order")
    st = st.model_copy(deep=True)
    st.orders = [o for o in st.orders if o.id != order_id]  # S14
    return st


def modify_order(st: SimState, bars: Bars, order_id: str, m: ModifyIn) -> SimState:
    if st.status != "active":
        raise SimError("this session has ended")
    st = st.model_copy(deep=True)
    o = next((x for x in st.orders if x.id == order_id), None)
    if o is None:
        raise SimError("no such open order")
    last = float(bars.close[st.bar])
    price = m.price if m.price is not None else o.price
    up = o.side == "buy"
    if o.type == "stop_market" and (price <= last if up else price >= last):
        raise SimError("a buy stop must be above the price, a sell stop below it")
    if o.type == "limit" and (price >= last if up else price <= last):
        raise SimError("that limit price would fill now: use a market order")
    o.price = price
    if m.qty is not None:
        o.qty = m.qty
    return st


def set_leverage(st: SimState, bars: Bars, lev: float, rs: RuleSet | None) -> SimState:
    cap = max_leverage(rs)
    if not 1 <= lev <= cap:
        raise SimError(f"leverage must be between 1x and {cap:g}x")
    st = st.model_copy(deep=True)
    last = float(bars.close[st.bar])
    if st.position is not None and st.position.qty * last / lev > equity(st, last) + EPS:
        raise SimError("not enough margin for that leverage with the open position")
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


def _pending(st: SimState, bars: Bars, ctx: MarketContext, i: int) -> None:
    """Fill resting orders touched in bar i, nearest to the open first (hook of _advance)."""
    op, hi, lo = float(bars.open[i]), float(bars.high[i]), float(bars.low[i])
    for o in sorted(st.orders, key=lambda x: abs(x.price - op)):
        if o not in st.orders or o.created_bar >= i:
            continue
        px = _fill_price(o, op, hi, lo)
        if px is None:
            continue
        st.orders.remove(o)
        pos = st.position
        qty = o.qty
        if o.reduce_only:
            if pos is None or (pos.side == "long") == (o.side == "buy"):
                continue  # nothing left to reduce
            qty = min(qty, pos.qty)
        elif not _margin_ok(st, o.side, qty, px):
            continue  # cancelled at fill time: not enough margin
        _fill(
            st,
            bars,
            ctx,
            side=o.side,
            qty=qty,
            price=px,
            fee_rate=rules.SIM_MAKER_FEE if o.type == "limit" else rules.SIM_TAKER_FEE,
            at_bar=i,
            reduce_only=o.reduce_only,
            stop=o.stop_price,
            target=o.target_price,
            intent=Intent(reason_tag=o.reason_tag, confidence_1to5=o.confidence_1to5),
            now_ms=None,
        )


def advance(
    st: SimState, bars: Bars, ctx: MarketContext, rs: RuleSet | None, n: int = 1
) -> SimState:
    """Reveal up to n more candles: position exits first, then resting orders (D-030)."""
    if st.mode != "free":
        raise SimError("guided sessions advance by deciding")
    st = st.model_copy(deep=True)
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
            hook=lambda s, i: _pending(s, bars, ctx, i),
            exit_fee=rules.SIM_TAKER_FEE,
            chunk_ms=900_000 if st.spec.ctx_scale > 1 else None,  # D-031: marks per 15 min
        )
        if had and st.position is None:  # closed by SL / TP / liquidation / breach (S17)
            st.orders = [o for o in st.orders if not o.reduce_only]
        if st.status != "active":
            st.orders = []
        elif st.bar >= st.spec.last_trade_bar:
            _end(st, bars)
    if st.status == "active":
        observe(st, bars, ctx)
    return st


def _end(st: SimState, bars: Bars) -> None:
    end = st.bar
    if st.position is not None:
        _close_qty(st, st.position.qty, float(bars.close[end]), rules.SIM_TAKER_FEE)
        _finish_trade(st, bars, end, "forced_end", int(bars.close_time[end]), None, forced=True)
    st.orders = []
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
