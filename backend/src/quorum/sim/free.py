"""Free-play replay (D-029): the market advances candle by candle; the trader acts any time.

- Market orders fill at the close of the last visible candle (+ fee); the next candle is unknown.
- TP / SL are prices; checked inside every following candle exactly as in guided mode (D-028).
- One position at a time; an opposite-side order while in a position is refused.
- Every order is a `user_initiated` DecisionEvent. Every `dp_every` candles the engine also takes an
  observation snapshot (state + hidden context); `finalize` makes each a `scheduled` event whose
  action is what the trader did in the following candles.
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
    Position,
    SimError,
    SimState,
    _advance,
    _close_qty,
    _dt,
    _fee,
    _finish_trade,
    _sign,
    equity,
    snapshot,
)
from quorum.sim.scenario import MarketContext


class OrderIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    kind: Literal["BUY", "SELL", "CLOSE", "SET_TPSL"]
    size_pct_equity: Literal[25, 50, 100, 200, 400] | None = None  # BUY / SELL
    stop_price: float | None = Field(default=None, gt=0)  # BUY / SELL / SET_TPSL (None = no SL)
    target_price: float | None = Field(default=None, gt=0)  # BUY / SELL / SET_TPSL (None = no TP)
    close_pct: Literal[25, 50, 75, 100] | None = None  # CLOSE
    reason_tag: str | None = Field(default=None, max_length=40)
    confidence_1to5: int | None = Field(default=None, ge=1, le=5)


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


def _check_levels(side: str, price: float, stop: float | None, target: float | None) -> None:
    s = _sign(side)
    if stop is not None and s * (price - stop) <= 0:
        raise SimError("stop loss must be below the price for a long, above it for a short")
    if target is not None and s * (target - price) <= 0:
        raise SimError("take profit must be above the price for a long, below it for a short")


def place_order(st: SimState, bars: Bars, ctx: MarketContext, o: OrderIn, now_ms: int) -> SimState:
    if st.mode != "free":
        raise SimError("guided sessions take decisions, not orders")
    if not in_window(st):
        raise SimError("this session has ended")
    st = st.model_copy(deep=True)
    observe(st, bars, ctx)  # the snapshot is the state before this order
    b = st.bar
    price = float(bars.close[b])
    at_ms = int(bars.close_time[b])
    before, context = snapshot(st, bars, ctx)
    dec_id = f"{st.run_id[:8]}-d{len(st.decisions) + 1:03d}"
    pos = st.position
    action: Action
    execution = Execution()
    size = None
    reduce = None

    if o.kind in ("BUY", "SELL"):
        side: Literal["long", "short"] = "long" if o.kind == "BUY" else "short"
        if o.size_pct_equity is None:
            raise SimError("choose a size")
        if pos is not None and pos.side != side:
            raise SimError("close the open position first (no hedging)")
        eq = equity(st, price)
        notional = eq * o.size_pct_equity / 100.0
        existing = pos.qty * price if pos else 0.0
        size = o.size_pct_equity
        if (existing + notional) / max(eq, 1e-9) > rules.SIM_LEVERAGE_CAP + 1e-9:
            action = "ADD" if pos else ("ENTER_LONG" if side == "long" else "ENTER_SHORT")
            execution = Execution(result="rejected", reject_reason="leverage above 10x")
        else:
            qty = notional / price
            fee = _fee(qty, price)
            st.balance -= fee
            if pos is None:
                _check_levels(side, price, o.stop_price, o.target_price)
                risk = abs(price - o.stop_price) * qty if o.stop_price is not None else None
                st.position = Position(
                    side=side,
                    qty=qty,
                    avg_entry=price,
                    first_entry=price,
                    max_qty=qty,
                    stop=o.stop_price,
                    target=o.target_price,
                    init_stop=o.stop_price,
                    init_risk=risk,
                    opened_bar=b,
                    opened_ms=at_ms,
                    equity_at_open=eq,
                    fees=fee,
                    best_price=price,
                    entry_decision_id=dec_id,
                )
                action = "ENTER_LONG" if side == "long" else "ENTER_SHORT"
            else:
                underwater = _sign(pos.side) * (price - pos.avg_entry) < 0
                pos.avg_entry = (pos.avg_entry * pos.qty + price * qty) / (pos.qty + qty)
                pos.qty += qty
                pos.max_qty = max(pos.max_qty, pos.qty)
                pos.adds += 1
                pos.adds_underwater += int(underwater)
                pos.fees += fee
                action = "ADD"
            execution = Execution(fill_price=price, fee=fee, result="filled")
    elif o.kind == "SET_TPSL":
        if pos is None:
            raise SimError("no open position")
        _check_levels(pos.side, price, o.stop_price, o.target_price)
        pos.stop, pos.target = o.stop_price, o.target_price
        if pos.init_stop is None and o.stop_price is not None:  # first stop defines 1R
            pos.init_stop = o.stop_price
            pos.init_risk = abs(pos.avg_entry - o.stop_price) * pos.qty
        action = "MOVE_STOP"
        execution = Execution(result="filled")
    else:  # CLOSE
        if pos is None:
            raise SimError("no open position")
        if o.close_pct is None:
            raise SimError("choose how much to close")
        qty = pos.qty * o.close_pct / 100.0
        fee = _fee(qty, price)
        if o.close_pct == 100:
            _close_qty(st, pos.qty, price)
            _finish_trade(st, bars, b, "manual", at_ms, dec_id)
            action = "EXIT"
        else:
            _close_qty(st, qty, price)
            action, reduce = "REDUCE", o.close_pct
        execution = Execution(fill_price=price, fee=fee, result="filled")

    after = st.position
    entering = action in ("ENTER_LONG", "ENTER_SHORT") and execution.result == "filled"
    st.decisions.append(
        DecisionEvent(
            event_id=dec_id,
            session_id=st.run_id,
            seq=len(st.decisions),
            origin="simulated",
            scenario_id=st.spec.scenario_id,
            trigger="user_initiated",
            as_of=_dt(at_ms),
            wall_clock_at=_dt(now_ms),
            action=action,
            symbol=bars.symbol,
            size_pct_equity=size,
            reduce_fraction=reduce,
            intent=Intent(
                reason_tag=o.reason_tag,
                confidence_1to5=o.confidence_1to5,
                planned_stop=after.stop if after and (entering or action == "MOVE_STOP") else None,
                planned_target=after.target
                if after and (entering or action == "MOVE_STOP")
                else None,
            ),
            state_before=before,
            context=context,
            execution=execution,
        )
    )
    return st


def advance(
    st: SimState, bars: Bars, ctx: MarketContext, rs: RuleSet | None, n: int = 1
) -> SimState:
    """Reveal up to n more candles (TP/SL/liquidation and live limits checked on each)."""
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
        _advance(st, bars, rs, st.bar + 1, free=True)
        if st.status == "active" and st.bar >= st.spec.last_trade_bar:
            _end(st, bars)
    if st.status == "active":
        observe(st, bars, ctx)
    return st


def _end(st: SimState, bars: Bars) -> None:
    end = st.bar
    if st.position is not None:
        _close_qty(st, st.position.qty, float(bars.close[end]))
        _finish_trade(st, bars, end, "forced_end", int(bars.close_time[end]), None, forced=True)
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
                symbol=bars.symbol,
                state_before=ob.state_before,
                context=ob.context,
                field_provenance={"action": "derived"},
            )
        )
    return out
