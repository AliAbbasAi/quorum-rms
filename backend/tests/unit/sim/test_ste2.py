"""STE-2 (D-033): practice risk limits and the order preview, hand-worked on flat bars at 100.

Account 10,000, leverage 10x, taker 0.05%, maker 0.02%, BTCUSDT maintenance 0.4%, no slippage.
"""

from __future__ import annotations

import pytest

from quorum.sim.engine import RiskLimits, new_state
from quorum.sim.free import (
    OrderIn,
    OrderRejectedError,
    advance,
    close_position,
    place_order,
    preview_order,
)
from quorum.sim.scenario import build_context
from tests.unit.sim.test_engine import T0, make_bars, spec


def start(limits: RiskLimits | None = None, over=None):  # type: ignore[no-untyped-def]
    bars = make_bars(over=over)
    st = new_state("ste20001", spec(), 10_000, None, mode="free")
    if limits is not None:
        st = st.model_copy(update={"risk_limits": limits})
    return st, bars, build_context(bars)


def order(st, bars, ctx, **o):  # type: ignore[no-untyped-def]
    return place_order(st, bars, ctx, OrderIn(**o), now_ms=T0)


def test_max_notional() -> None:
    st, bars, ctx = start(RiskLimits(max_notional=5_000))
    with pytest.raises(OrderRejectedError, match="6,000 USDT, above your limit of 5,000"):
        order(st, bars, ctx, side="buy", qty=60)
    st = order(st, bars, ctx, side="buy", qty=50)  # exactly 5,000: allowed
    with pytest.raises(OrderRejectedError, match="above your limit"):
        order(st, bars, ctx, side="buy", qty=1)  # add to 5,100
    st = order(st, bars, ctx, side="sell", qty=10)  # reducing is always allowed
    assert st.position is not None and st.position.qty == pytest.approx(40)


def test_max_risk_per_trade_needs_a_stop() -> None:
    st, bars, ctx = start(RiskLimits(max_risk_pct=1))
    with pytest.raises(OrderRejectedError, match="needs a stop loss"):
        order(st, bars, ctx, side="buy", qty=10)
    with pytest.raises(OrderRejectedError, match=r"risk would be 1\.50% of equity"):
        order(st, bars, ctx, side="buy", qty=30, stop_price=95)  # 30 x 5 = 150 = 1.5%
    st = order(st, bars, ctx, side="buy", qty=10, stop_price=95)  # 50 = 0.5%
    assert st.position is not None


def test_max_trades_per_day_at_placement_and_at_trigger() -> None:
    st, bars, ctx = start(RiskLimits(max_trades_per_day=1), over={31: (100, 100.5, 97.5, 99)})
    st = order(st, bars, ctx, side="buy", type="limit", price=98, qty=1)  # resting, 0 trades yet
    st = order(st, bars, ctx, side="buy", qty=1)  # trade 1 of 1
    st = close_position(st, bars, ctx, 100, now_ms=T0)
    with pytest.raises(OrderRejectedError, match=r"trade limit reached for today \(1\)"):
        order(st, bars, ctx, side="sell", qty=1)
    st = advance(st, bars, ctx, None, n=2)  # bar 31 reaches 98: the limit would open trade 2
    rec = next(r for r in st.order_log if r.id == "o1")
    assert rec.status == "CANCELLED" and "(when triggered)" in (rec.history[-1].reason or "")
    assert st.position is None


def test_preview_market_order_hand_values() -> None:
    st, bars, ctx = start()
    # 100,000 notional at 10x: qty 1,000, fee 50, margin 10,000; liq = 100 + (400 - 9,950)/1,000
    p = preview_order(st, bars, ctx, OrderIn(side="buy", notional=100_000, stop_price=99))
    assert p.ok and p.fills_now and p.qty == pytest.approx(1_000)
    assert (p.fee, p.margin) == (pytest.approx(50), pytest.approx(10_000))
    assert p.liquidation_price == pytest.approx(90.45)
    assert (p.risk_amount, p.risk_pct) == (pytest.approx(1_000), pytest.approx(10))
    assert st.order_log == [] and st.position is None  # nothing stored


def test_preview_resting_and_refused_orders() -> None:
    st, bars, ctx = start()
    p = preview_order(st, bars, ctx, OrderIn(side="buy", type="limit", price=98, qty=10))
    assert p.ok and not p.fills_now and p.fee == pytest.approx(0.0002 * 980)  # maker
    p = preview_order(st, bars, ctx, OrderIn(side="buy", qty=1, stop_price=101))
    assert not p.ok and p.reason == "stop loss must be below the price for a long"
    # a resting order's liquidation estimate assumes it fills at its price
    p = preview_order(st, bars, ctx, OrderIn(side="buy", type="limit", price=98, notional=98_000))
    assert p.ok and p.liquidation_price == pytest.approx(
        98 + (0.004 * 98_000 - (10_000 - 19.6)) / 1_000
    )
