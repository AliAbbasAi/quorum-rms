"""Live equity checks (sim mode): firm semantics applied to intrabar equity."""

from __future__ import annotations

import pytest

from quorum.engine.prop.live import LiveState, live_update
from quorum.engine.prop.ruleset import load_ruleset


def step(
    pid: str,
    st: LiveState,
    *,
    bar: int,
    day: int,
    balance: float,
    eq_close: float,
    eq_worst: float,
    floating: float = 0.0,
    weekend: bool = False,
) -> LiveState:
    return live_update(
        load_ruleset(pid, account_size=100_000),
        st,
        bar=bar,
        day=day,
        balance=balance,
        equity_close=eq_close,
        equity_worst=eq_worst,
        floating_worst=floating,
        weekend_open=weekend,
    )


def test_ftmo_breaches_only_below_floor_on_equity() -> None:
    st = LiveState.begin(100_000)
    ok = step("ftmo_2step", st, bar=1, day=1, balance=100_000, eq_close=96_000, eq_worst=95_000)
    assert ok.breach is None  # exactly at the 95,000 daily floor
    bad = step("ftmo_2step", st, bar=1, day=1, balance=100_000, eq_close=96_000, eq_worst=94_999.99)
    assert bad.breach is not None and bad.breach.rule == "daily_loss"


def test_breakout_daily_floor_from_day_balance_breaches_at_floor() -> None:
    st = LiveState.begin(100_000)
    st = step(
        "breakout_classic", st, bar=1, day=1, balance=105_000, eq_close=105_000, eq_worst=105_000
    )
    # day 2 anchor = 105,000 balance -> floor 101,850; touching it breaches (le)
    st2 = step(
        "breakout_classic", st, bar=2, day=2, balance=105_000, eq_close=102_000, eq_worst=101_850
    )
    assert st2.floors.daily_floor == pytest.approx(101_850)
    assert st2.breach is not None and st2.breach.rule == "daily_loss"


def test_fundingpips_daily_uses_higher_of_balance_and_equity() -> None:
    st = LiveState.begin(100_000)
    # end of day 1: balance 105,000, equity 107,000 (open profit)
    st = step(
        "fundingpips_zero", st, bar=1, day=1, balance=105_000, eq_close=107_000, eq_worst=107_000
    )
    st = step(
        "fundingpips_zero", st, bar=2, day=2, balance=105_000, eq_close=106_000, eq_worst=104_000
    )
    assert st.floors.daily_floor == pytest.approx(103_790)  # 107,000 - 3%
    assert st.breach is None


def test_zero_trailing_equity_locks_and_weekend_breach() -> None:
    st = LiveState.begin(100_000)
    st = step(
        "fundingpips_zero", st, bar=1, day=1, balance=100_000, eq_close=105_000, eq_worst=104_000
    )
    st = step(
        "fundingpips_zero", st, bar=2, day=1, balance=110_000, eq_close=110_000, eq_worst=110_000
    )
    assert st.floors.max_loss_floor == pytest.approx(100_000)  # locked at the start
    wk = step(
        "fundingpips_zero",
        st,
        bar=3,
        day=2,
        balance=110_000,
        eq_close=110_000,
        eq_worst=110_000,
        weekend=True,
    )
    assert wk.breach is not None and wk.breach.rule == "weekend_holding"


def test_breach_is_sticky() -> None:
    st = LiveState.begin(100_000)
    st = step("breakout_turbo", st, bar=1, day=1, balance=100_000, eq_close=97_000, eq_worst=96_000)
    assert st.breach is not None
    again = step(
        "breakout_turbo", st, bar=2, day=1, balance=100_000, eq_close=100_000, eq_worst=100_000
    )
    assert again.breach == st.breach
