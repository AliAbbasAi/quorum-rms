"""STE-1 (D-032): ledger, order lifecycle, idempotency, slippage, funding, rounding, events.

Flat bars at 100 (high 101, low 99), BTCUSDT precision (tick 0.1, step 0.001). First visible close
is bar 29; bar 30 is the next candle. Hand-worked numbers in the comments.
"""

from __future__ import annotations

import pytest

from quorum.sim.engine import new_state
from quorum.sim.free import (
    OrderIn,
    OrderRejectedError,
    TpSlIn,
    advance,
    cancel_order,
    close_position,
    place_order,
    set_tpsl,
)
from quorum.sim.scenario import build_context
from tests.unit.sim.test_engine import T0, make_bars, spec

STEP = 900_000


def start(over=None, slippage: float = 0.0):  # type: ignore[no-untyped-def]
    bars = make_bars(over=over)
    st = new_state("ste10001", spec(), 10_000, None, mode="free", slippage=slippage)
    return st, bars, build_context(bars)


def order(st, bars, ctx, **o):  # type: ignore[no-untyped-def]
    return place_order(st, bars, ctx, OrderIn(**o), now_ms=T0)


def ledger_sum(st) -> float:  # type: ignore[no-untyped-def]
    return sum(e.amount for e in st.outbox_ledger)


def test_ledger_reconciles_to_the_balance_and_fees_book_once() -> None:
    funding = {T0 + 32 * STEP: 0.0001}
    st, bars, ctx = start({31: (100, 102.5, 99.5, 102), 34: (100, 100.5, 97.5, 99)})
    st = order(st, bars, ctx, side="buy", qty=10)  # fee 0.5
    st = advance(st, bars, ctx, None, n=2, funding=funding)  # bar 31 closes 102
    st = close_position(st, bars, ctx, 50, now_ms=T0)  # sell 5 at 102: +10 gross, fee 0.255
    st = order(st, bars, ctx, side="sell", qty=8)  # close 5 (+10, fee 0.255), short 3 (fee 0.153)
    st = order(st, bars, ctx, side="buy", type="limit", price=98, qty=3)  # resting
    st = advance(st, bars, ctx, None, n=4, funding=funding)  # funding bar 32, limit fills bar 34
    assert st.position is None and len(st.trades) == 2
    assert st.balance == pytest.approx(10_000 + ledger_sum(st), abs=1e-8)
    fees = [e.amount for e in st.outbox_ledger if e.kind == "fee"]
    assert len(fees) == 5  # buy, sell 5, sell 8 (close part + short part), limit close: once each
    assert sum(fees) == pytest.approx(-(0.5 + 0.255 + 0.255 + 0.153 + 0.0002 * 3 * 98))
    fund = [e for e in st.outbox_ledger if e.kind == "funding"]
    assert len(fund) == 1 and fund[0].amount == pytest.approx(3 * 100 * 0.0001)  # short receives


def test_funding_is_on_the_trade_and_in_net_pnl() -> None:
    funding = {T0 + 30 * STEP: 0.0002, T0 + 31 * STEP: -0.0001}
    st, bars, ctx = start()
    st = order(st, bars, ctx, side="buy", qty=10)  # long 10 @ 100
    st = advance(st, bars, ctx, None, n=2, funding=funding)
    # pays 10*100*0.0002 = 0.2, then receives 10*100*0.0001 = 0.1
    st = close_position(st, bars, ctx, 100, now_ms=T0)
    t = st.trades[0]
    assert t.funding == pytest.approx(-0.1)
    assert t.realized_pnl == pytest.approx(0 - 0.5 - 0.5 - 0.1)
    assert [e.type for e in st.outbox_events].count("funding_settled") == 2


def test_slippage_on_market_and_stop_fills_not_on_limits() -> None:
    st, bars, ctx = start({31: (100, 100.5, 94, 95), 33: (100, 100.5, 93.5, 99)}, slippage=0.0001)
    st = order(st, bars, ctx, side="buy", qty=1, stop_price=95)
    d = st.decisions[-1].execution
    assert (d.reference_price, d.fill_price) == (100, pytest.approx(100.01))
    assert d.slippage == pytest.approx(0.01)
    st = advance(st, bars, ctx, None, n=2)  # bar 31: stop 95 -> sells at 95 x (1 - 0.0001)
    assert st.trades[0].exit_price == pytest.approx(95 * 0.9999)
    # price is 95 after the stop; a buy limit at 94 rests until bar 33 (low 93.5)
    st = order(st, bars, ctx, side="buy", type="limit", price=94, qty=1)
    st = advance(st, bars, ctx, None, n=2)
    fill = next(e for e in reversed(st.outbox_events) if e.type == "fill")
    assert fill.payload["price"] == 94 and fill.payload["slippage"] == 0  # limit: no slippage


def test_order_lifecycle_states_and_reasons() -> None:
    st, bars, ctx = start()
    st = order(st, bars, ctx, side="buy", qty=1)
    st = order(st, bars, ctx, side="buy", type="limit", price=90, qty=1)
    st = cancel_order(st, "o2")
    st = order(st, bars, ctx, side="sell", type="limit", price=110, qty=1)
    with pytest.raises(OrderRejectedError) as rej:
        order(st, bars, ctx, side="buy", qty=1, stop_price=105)  # SL above a long
    after = rej.value.state
    log = {r.id: [h.status for h in r.history] for r in after.order_log}
    assert log["o1"] == ["NEW", "ACCEPTED", "FILLED"]
    assert log["o2"] == ["NEW", "ACCEPTED", "CANCELLED"]
    assert log["o3"] == ["NEW", "ACCEPTED"]
    assert log["o4"] == ["NEW", "REJECTED"]
    assert after.order_log[-1].history[-1].reason == "stop loss must be below the price for a long"
    st = after
    while st.status == "active":
        st = advance(st, bars, ctx, None, n=10)
    o3 = next(r for r in st.order_log if r.id == "o3")
    assert o3.status == "EXPIRED" and o3.history[-1].reason == "replay window ended"


def test_idempotent_client_order_id() -> None:
    st, bars, ctx = start()
    a = order(st, bars, ctx, side="buy", qty=1, client_order_id="k1")
    b = order(a, bars, ctx, side="buy", qty=1, client_order_id="k1")  # double click
    assert b is a and len(b.order_log) == 1 and b.position is not None
    assert b.position.qty == pytest.approx(1)


def test_instrument_rounding() -> None:
    st, bars, ctx = start()
    st = order(st, bars, ctx, side="buy", qty=0.0019)  # rounds down to the 0.001 step
    assert st.position is not None and st.position.qty == pytest.approx(0.001)
    with pytest.raises(OrderRejectedError, match="below the minimum"):
        order(st, bars, ctx, side="buy", notional=0.05)  # 0.0005 BTC
    st = order(st, bars, ctx, side="sell", type="limit", price=110.04, qty=0.001, reduce_only=True)
    assert st.orders[0].price == pytest.approx(110.0)  # tick 0.1


def test_events_are_ordered_in_replay_time() -> None:
    st, bars, ctx = start({31: (100, 100.5, 94, 95)})
    st = order(st, bars, ctx, side="buy", qty=1, stop_price=96)
    st = set_tpsl(st, bars, ctx, TpSlIn(stop_price=95), now_ms=T0)
    st = advance(st, bars, ctx, None, n=3)
    types = [e.type for e in st.outbox_events]
    assert types[:5] == ["order_new", "order_accepted", "fill", "position_opened", "order_filled"]
    assert "tpsl_set" in types and types[-1] == "position_closed"
    times = [e.at_ms for e in st.outbox_events]
    assert times == sorted(times)
