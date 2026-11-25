"""Replay core: PROP_RULES.md §6 edge cases, worked by hand on a 10,000 account."""

from __future__ import annotations

from typing import Any

import pytest

from quorum.engine.prop.core import replay
from quorum.engine.prop.ruleset import load_ruleset, preset_ids
from quorum.schemas.prop import RuleSet


def rules(**limits: Any) -> RuleSet:
    phases = limits.pop("phases", [{"name": "p1", "profit_target_pct": 50}])
    return RuleSet(
        id="t",
        display_name="t",
        version=1,
        account_size=10_000,
        phases=phases,
        limits={"max_loss_pct": 10, **limits},
    )


def run(rs: RuleSet, amounts: list[float], days: list[int] | None = None, **kw: Any):
    return replay(rs, amounts, return_scaled=False, days=days, **kw)


def test_presets_load() -> None:
    assert {"instant_funding_strict", "one_step_trailing", "two_step_standard"} <= set(preset_ids())
    rs = load_ruleset("two_step_standard", account_size=25_000)
    assert rs.account_size == 25_000 and len(rs.phases) == 2


# --- max loss: exactly at limit vs one cent over --------------------------------


def test_static_max_loss_exactly_at_limit_is_allowed() -> None:
    out = run(rules(), [-1000.0])  # balance 9000 = floor
    assert out.status == "incomplete"


def test_static_max_loss_one_cent_over_fails() -> None:
    out = run(rules(), [-1000.01])
    assert (out.status, out.rule, out.event) == ("failed", "max_loss", 0)
    assert out.value_pct == pytest.approx(10.0001)
    assert out.limit_pct == 10


# --- daily loss ---------------------------------------------------------------------


def test_daily_loss_at_limit_ok_cent_over_fails() -> None:
    rs = rules(daily_loss_pct=5)
    assert run(rs, [-500.0], days=[1]).status == "incomplete"
    out = run(rs, [-500.01], days=[1])
    assert (out.status, out.rule) == ("failed", "daily_loss")


def test_daily_loss_resets_each_day() -> None:
    rs = rules(daily_loss_pct=5)
    assert run(rs, [-400.0, -400.0], days=[1, 2]).status == "incomplete"  # 4% each day
    out = run(rs, [-400.0, -400.0], days=[1, 1])  # 8% in one day
    assert (out.rule, out.event) == ("daily_loss", 1)
    # day 2 reference is the day-2 starting balance 9600: 5% of 9600 = 480
    assert run(rs, [-400.0, -480.0], days=[1, 2]).status == "incomplete"
    assert run(rs, [-400.0, -480.01], days=[1, 2]).rule == "daily_loss"


def test_daily_loss_initial_balance_basis() -> None:
    rs = rules(daily_loss_pct=5, daily_loss_basis="initial_balance")
    # day 2 starts at 9600; allowed loss = 5% of 10,000 = 500
    assert run(rs, [-400.0, -500.0], days=[1, 2]).status == "incomplete"
    assert run(rs, [-400.0, -500.01], days=[1, 2]).rule == "daily_loss"


def test_daily_loss_not_checked_without_days() -> None:
    rs = rules(daily_loss_pct=5)
    assert run(rs, [-400.0, -400.0], days=None).status == "incomplete"


# --- trailing max loss ------------------------------------------------------------------


def test_trailing_intraday_vs_eod_same_day() -> None:
    # +1000 then -700 on the same day. Intraday mark 11,000 -> floor 10,000 -> 10,300 ok...
    # use 6%: intraday floor 11,000 - 600 = 10,400 -> 10,300 breaches; EOD mark still 10,000
    intraday = rules(max_loss_pct=6, max_loss_type="trailing_intraday")
    eod = rules(max_loss_pct=6, max_loss_type="trailing_eod")
    out = run(intraday, [1000.0, -700.0], days=[1, 1])
    assert (out.rule, out.event) == ("max_loss", 1)
    assert out.value_pct == pytest.approx(7.0)  # 700 below the 11,000 mark
    assert run(eod, [1000.0, -700.0], days=[1, 1]).status == "incomplete"
    # next day the EOD mark is 11,000 -> floor 10,400
    assert run(eod, [1000.0, -601.0], days=[1, 2]).rule == "max_loss"


def test_trailing_lock_at_initial() -> None:
    # Day 1 +1000 -> EOD mark 11,000 -> floor 10,400; with lock the floor caps at 10,000.
    unlocked = rules(max_loss_pct=6, max_loss_type="trailing_eod")
    locked = rules(max_loss_pct=6, max_loss_type="trailing_eod", max_loss_lock_at_initial=True)
    assert run(unlocked, [1000.0, -900.0], days=[1, 2]).rule == "max_loss"
    assert run(locked, [1000.0, -900.0], days=[1, 2]).status == "incomplete"  # 10,100 >= 10,000
    assert run(locked, [1000.0, -1000.01], days=[1, 2]).rule == "max_loss"


def test_trailing_eod_without_clock_is_flagged() -> None:
    out = run(rules(max_loss_type="trailing_eod"), [100.0], days=None)
    assert "trailing_eod_approximated_per_trade" in out.flags


# --- targets, phases, days ---------------------------------------------------------------


def test_two_phase_pass_with_exact_targets() -> None:
    rs = load_ruleset("two_step_standard")
    out = run(rs, [800.0, 500.0], days=[1, 2])  # exactly 8%, then exactly 5% on a fresh 10k
    assert out.status == "passed"
    assert [p.status for p in out.phases] == ["passed", "passed"]
    assert out.phases[1].start_balance == 10_000
    assert out.units_used == 2


def test_phase_one_pass_then_incomplete() -> None:
    out = run(load_ruleset("two_step_standard"), [800.0, 100.0], days=[1, 2])
    assert out.status == "incomplete" and out.phase_index == 1
    assert [p.status for p in out.phases] == ["passed", "in_progress"]


def test_min_trading_days_delays_pass() -> None:
    rs = rules(phases=[{"name": "p1", "profit_target_pct": 5, "min_trading_days": 3}])
    out = run(rs, [600.0, 10.0, 10.0], days=[1, 2, 3])
    assert (out.status, out.event) == ("passed", 2)
    assert run(rs, [600.0], days=None).status == "incomplete"  # days unknown -> cannot confirm


def test_max_days() -> None:
    rs = rules(phases=[{"name": "p1", "profit_target_pct": 5, "max_days": 2}])
    out = run(rs, [10.0, 10.0, 10.0], days=[1, 2, 3])
    assert (out.rule, out.event) == ("max_days", 2)


# --- consistency ------------------------------------------------------------------------------


def test_consistency_failure_at_target() -> None:
    rs = rules(phases=[{"name": "p1", "profit_target_pct": 8}], consistency_max_day_share_pct=50)
    out = run(rs, [700.0, 100.0], days=[1, 2])  # best day 700 / 800 = 87.5% > 50%
    assert (out.rule, out.value_pct) == ("consistency", pytest.approx(87.5))
    assert run(rs, [400.0, 400.0], days=[1, 2]).status == "passed"  # 50% exactly is allowed


def test_consistency_at_end_for_no_target_phase() -> None:
    rs = load_ruleset("instant_funding_strict")
    out = run(rs, [600.0, 100.0, 100.0], days=[1, 2, 3])  # 600 / 800 = 75% > 40%
    assert out.rule == "consistency"
    assert run(rs, [300.0, 300.0, 200.0], days=[1, 2, 3]).status == "incomplete"  # 37.5%


# --- per-trade rules and sizing -------------------------------------------------------------


def test_per_trade_rules() -> None:
    assert run(rules(max_risk_per_trade_pct=2), [10.0], risk_pct=[2.5]).rule == (
        "max_risk_per_trade"
    )
    assert run(rules(max_risk_per_trade_pct=2), [10.0], risk_pct=[2.0]).status == "incomplete"
    assert run(rules(max_leverage=5), [10.0], leverage=[10.0]).rule == "max_leverage"
    assert run(rules(weekend_holding="forbidden"), [10.0], weekend=[True]).rule == (
        "weekend_holding"
    )


def test_return_scaled_compounds_on_account_balance() -> None:
    # -5% then -5.3%: 10,000 -> 9,500 -> 8,996.5 (< 9,000 floor)
    out = replay(rules(), [-0.05, -0.053], return_scaled=True)
    assert (out.rule, out.event) == ("max_loss", 1)
    assert out.value_pct == pytest.approx(10.035)
