"""Replay trading parity (D-030, docs/SIM_SPEC.md §9): acceptance cases S01-S20, by hand.

Flat bars: price 100, high 101, low 99, with chosen bars overridden. Account 10,000, leverage 10x,
taker 0.05%, maker 0.02%, BTCUSDT maintenance 0.4%. First visible close = bar 29; the next
candle revealed is bar 30. Window: observation every 4 bars, 5 observations, ends at bar 49.
"""

from __future__ import annotations

import pytest

from quorum.engine.behavioral.features import compute_features
from quorum.engine.context import build_context as session_context
from quorum.engine.prop.ruleset import load_ruleset
from quorum.sim.engine import SimError, new_state
from quorum.sim.finalize import finalize
from quorum.sim.free import (
    ModifyIn,
    OrderIn,
    TpSlIn,
    advance,
    cancel_order,
    close_position,
    liquidation_price,
    modify_order,
    place_order,
    set_leverage,
    set_tpsl,
)
from quorum.sim.scenario import build_context
from tests.unit.sim.test_engine import T0, make_bars, spec

Bar = tuple[float, float, float, float]


def start(over: dict[int, Bar] | None = None, profile: str | None = None):  # type: ignore[no-untyped-def]
    bars = make_bars(over=over)
    rs = load_ruleset(profile, account_size=10_000) if profile else None
    return new_state("free0001", spec(), 10_000, rs, mode="free"), bars, build_context(bars), rs


def order(st, bars, ctx, **o):  # type: ignore[no-untyped-def]
    return place_order(st, bars, ctx, OrderIn(**o), now_ms=T0)


def test_s01_market_buy_taker_fee() -> None:
    st, bars, ctx, _ = start()
    st = order(st, bars, ctx, side="buy", notional=1_000)
    assert st.position is not None and st.position.qty == pytest.approx(10)
    assert st.balance == pytest.approx(10_000 - 0.5)  # 0.05% of 1,000


def test_s02_sell_part_of_a_long() -> None:
    st, bars, ctx, rs = start({30: (100, 102.5, 99.5, 102)})
    st = order(st, bars, ctx, side="buy", qty=10)
    st = advance(st, bars, ctx, rs)
    st = order(st, bars, ctx, side="sell", qty=4)  # at 102
    assert st.position is not None and st.position.qty == pytest.approx(6)
    assert st.balance == pytest.approx(10_000 - 0.5 + 8 - 0.204)
    assert [d.action for d in st.decisions] == ["ENTER_LONG", "REDUCE"]


def test_s03_selling_past_the_long_flips_short() -> None:
    st, bars, ctx, _ = start()
    st = order(st, bars, ctx, side="buy", qty=10)
    st = order(st, bars, ctx, side="sell", qty=15)
    assert st.position is not None and st.position.side == "short"
    assert st.position.qty == pytest.approx(5) and st.position.avg_entry == 100
    assert len(st.trades) == 1 and st.trades[0].exit_reason == "manual"
    assert st.balance == pytest.approx(10_000 - 0.5 - 0.5 - 0.25)
    assert [d.action for d in st.decisions] == ["ENTER_LONG", "EXIT", "ENTER_SHORT"]


def test_s04_reduce_only_larger_than_position_is_rejected() -> None:
    st, bars, ctx, _ = start()
    st = order(st, bars, ctx, side="buy", qty=10)
    with pytest.raises(SimError, match="larger than the position"):
        order(st, bars, ctx, side="sell", qty=15, reduce_only=True)
    with pytest.raises(SimError, match="no position to reduce"):
        order(st, bars, ctx, side="buy", qty=1, reduce_only=True)


@pytest.mark.parametrize(
    ("bar30", "filled_at"),
    [((100, 100.5, 97.5, 99), 98.0), ((96, 97, 95.5, 96.5), 96.0), ((100, 100.5, 98.01, 99), None)],
    ids=["S05-touch", "S06-gap-better", "S07-not-reached"],
)
def test_s05_s07_buy_limit(bar30: Bar, filled_at: float | None) -> None:
    st, bars, ctx, rs = start({30: bar30})
    st = order(st, bars, ctx, side="buy", type="limit", price=98, qty=10)
    assert st.position is None and len(st.orders) == 1
    st = advance(st, bars, ctx, rs)
    if filled_at is None:
        assert st.position is None and len(st.orders) == 1
        return
    assert st.position is not None and st.position.avg_entry == filled_at and not st.orders
    assert st.balance == pytest.approx(10_000 - 0.0002 * 10 * filled_at)  # maker


@pytest.mark.parametrize(
    ("bar30", "filled_at"),
    [((100, 102.5, 99.5, 102), 102.0), ((104, 104.5, 103, 104), 104.0)],
    ids=["S08-trigger", "S09-gap-worse"],
)
def test_s08_s09_buy_stop_market(bar30: Bar, filled_at: float) -> None:
    st, bars, ctx, rs = start({30: bar30})
    st = order(st, bars, ctx, side="buy", type="stop_market", price=102, qty=10)
    st = advance(st, bars, ctx, rs)
    assert st.position is not None and st.position.avg_entry == filled_at
    assert st.balance == pytest.approx(10_000 - 0.0005 * 10 * filled_at)  # taker
    with pytest.raises(SimError, match="buy stop must be above"):
        order(st, bars, ctx, side="buy", type="stop_market", price=90, qty=1)


@pytest.mark.parametrize(
    ("bar31", "exit_px"),
    [((100, 111, 94, 100), 95.0), ((93, 94, 92, 93.5), 93.0)],
    ids=["S10-sl-wins", "S11-gap-through-sl"],
)
def test_s10_s11_stop_loss(bar31: Bar, exit_px: float) -> None:
    st, bars, ctx, rs = start({31: bar31})
    st = order(st, bars, ctx, side="buy", qty=10, stop_price=95, target_price=110)
    st = advance(st, bars, ctx, rs, n=2)
    t = st.trades[0]
    assert (t.exit_price, t.exit_reason) == (exit_px, "stop")


def test_s12_s13_tpsl_on_the_wrong_side_is_refused() -> None:
    st, bars, ctx, _ = start()
    long_ = order(st, bars, ctx, side="buy", qty=10)
    with pytest.raises(SimError, match="take profit must be above"):
        set_tpsl(long_, bars, ctx, TpSlIn(target_price=99), now_ms=T0)
    short = order(st, bars, ctx, side="sell", qty=10)
    with pytest.raises(SimError, match="stop loss must be above"):
        set_tpsl(short, bars, ctx, TpSlIn(stop_price=99), now_ms=T0)
    ok = set_tpsl(short, bars, ctx, TpSlIn(stop_price=102, target_price=95), now_ms=T0)
    assert ok.position is not None and (ok.position.stop, ok.position.target) == (102, 95)


def test_s14_cancelled_limit_never_fills() -> None:
    st, bars, ctx, rs = start({30: (100, 100.5, 97.5, 99)})
    st = order(st, bars, ctx, side="buy", type="limit", price=98, qty=10)
    st = cancel_order(st, st.orders[0].id)
    st = advance(st, bars, ctx, rs)
    assert st.position is None and st.balance == 10_000


def test_s15_modified_limit_fills_at_the_new_price() -> None:
    st, bars, ctx, rs = start({30: (100, 100.5, 98.5, 99)})
    st = order(st, bars, ctx, side="buy", type="limit", price=98, qty=10)
    st = modify_order(st, bars, st.orders[0].id, ModifyIn(price=99))
    st = advance(st, bars, ctx, rs)
    assert st.position is not None and st.position.avg_entry == 99


def test_s16_attached_tpsl_start_on_the_next_candle() -> None:
    # bar 30: limit 98 fills, and the same candle also reaches the attached SL 96
    st, bars, ctx, rs = start({30: (100, 100.5, 95.5, 99)})
    st = order(
        st, bars, ctx, side="buy", type="limit", price=98, qty=10, stop_price=96, target_price=103
    )
    st = advance(st, bars, ctx, rs)
    assert st.position is not None and st.position.stop == 96  # not stopped in the fill candle
    assert not st.trades


def test_s17_close_by_stop_cancels_reduce_only_orders() -> None:
    st, bars, ctx, rs = start({31: (99, 99.5, 94, 95)})
    st = order(st, bars, ctx, side="buy", qty=10, stop_price=95)
    st = order(st, bars, ctx, side="sell", type="limit", price=105, qty=10, reduce_only=True)
    st = order(st, bars, ctx, side="buy", type="limit", price=90, qty=1)  # not reduce-only
    st = advance(st, bars, ctx, rs, n=2)
    assert st.position is None and st.trades[0].exit_reason == "stop"
    assert [o.price for o in st.orders] == [90]


def test_s18_liquidation_at_full_leverage() -> None:
    # 10x: buy 100,000 notional (qty 1,000), fee 50 -> balance 9,950; maintenance 0.4% = 400
    # liquidation = 100 + (400 - 9,950) / 1,000 = 90.45
    st, bars, ctx, rs = start({31: (99, 99.5, 89, 90)})
    st = order(st, bars, ctx, side="buy", notional=100_000)
    assert liquidation_price(st) == pytest.approx(90.45)
    st = advance(st, bars, ctx, rs, n=2)
    t = st.trades[0]
    assert t.exit_reason == "liquidation" and t.exit_price == pytest.approx(90.45)
    assert st.balance == pytest.approx(9_950 - 9_550 - 45.225)  # maintenance less exit fee


def test_s19_margin_and_leverage_limits() -> None:
    st, bars, ctx, _ = start()
    with pytest.raises(SimError, match="insufficient margin"):
        order(st, bars, ctx, side="buy", notional=100_001)
    with pytest.raises(SimError, match="between 1x and 20x"):
        set_leverage(st, bars, 25, None)
    st = set_leverage(st, bars, 20, None)
    st = order(st, bars, ctx, side="buy", notional=150_000)  # allowed at 20x
    assert st.position is not None
    with pytest.raises(SimError, match="not enough margin"):
        set_leverage(st, bars, 5, None)


def test_s20_prop_breach_stops_everything() -> None:
    # Breakout Turbo: floor 9,700 (le). qty 100 at 100, fee 5 -> 9,995; low 96.96 -> 9,691
    st, bars, ctx, rs = start({31: (100, 100, 96.96, 99)}, profile="breakout_turbo")
    st = order(st, bars, ctx, side="buy", qty=100)
    st = order(st, bars, ctx, side="buy", type="limit", price=90, qty=1)
    st = advance(st, bars, ctx, rs, n=5)
    assert st.status == "breached" and st.bar == 31 and st.position is None and not st.orders
    with pytest.raises(SimError):
        order(st, bars, ctx, side="buy", qty=1)


def test_close_position_shortcut_and_observations() -> None:
    st, bars, ctx, rs = start()
    st = order(st, bars, ctx, side="buy", notional=5_000, stop_price=95)  # bar 29
    st = advance(st, bars, ctx, rs, n=6)  # bar 35
    st = close_position(st, bars, ctx, 50, now_ms=T0)
    st = close_position(st, bars, ctx, 100, now_ms=T0)
    while st.status == "active":
        st = advance(st, bars, ctx, rs, n=5)
    assert st.status == "finished" and [o.bar for o in st.obs] == [29, 33, 37, 41, 45]
    s = finalize(st, bars, data_origin="synthetic")
    sched = [d.action for d in s.decisions if d.trigger == "scheduled"]
    assert sched == ["ENTER_LONG", "EXIT", "STAND_ASIDE", "STAND_ASIDE", "STAND_ASIDE"]
    assert "latency" not in s.capabilities
    f16 = {f.id: f for f in compute_features(session_context(s))}["F16"]
    assert f16.measured.status == "not_computable" and "replay speed" in (f16.measured.reason or "")


def test_resting_order_margin_is_valued_at_the_current_price() -> None:
    # short 50 at 100; a sell limit at 120 adds exposure. Equity is valued at 100 (now),
    # not at 120 (where the short would be losing 1,000), so the order is accepted.
    st, bars, ctx, _ = start()
    st = order(st, bars, ctx, side="sell", qty=50)
    st = order(st, bars, ctx, side="sell", type="limit", price=120, qty=10)
    assert len(st.orders) == 1


def test_position_keeps_its_fill_history() -> None:
    """CHART_SPEC §4: open, add, cut are recorded with quantity, price and realized P&L."""
    st, bars, ctx, rs = start({30: (100, 102.5, 99.5, 102)})
    st = order(st, bars, ctx, side="buy", qty=10)  # open at 100
    st = advance(st, bars, ctx, rs)
    st = order(st, bars, ctx, side="buy", qty=5)  # add at 102
    st = order(st, bars, ctx, side="sell", qty=6)  # cut 6 at 102
    pos = st.position
    assert pos is not None
    assert [(f.effect, f.qty, f.price) for f in pos.fills] == [
        ("open", 10, 100),
        ("add", 5, 102),
        ("reduce", 6, 102),
    ]
    avg = (10 * 100 + 5 * 102) / 15
    cut = pos.fills[2]
    assert cut.realized == pytest.approx(6 * (102 - avg) - 0.0005 * 6 * 102)
    assert pos.qty == pytest.approx(9) and pos.fills[0].ms <= pos.fills[1].ms
