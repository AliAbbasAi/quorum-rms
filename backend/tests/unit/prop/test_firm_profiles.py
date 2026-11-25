"""Golden tests for firm-modelled profiles (docs/research/PROP_PROFILES_STAGE0.md §6).

Expected numbers are the firms' own published worked examples (sources S1-S12, verified
2026-11-26). Replays use raw currency amounts on the account size of each example.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from quorum.engine.prop.core import replay
from quorum.engine.prop.evaluator import evaluate
from quorum.engine.prop.ruleset import load_ruleset, preset_ids
from quorum.engine.prop.timeline import trading_day
from tests.builders import T0, Spec, session

FIRM_PROFILES = [p for p in preset_ids() if p.split("_")[0] in ("ftmo", "breakout", "fundingpips")]


def run(pid: str, size: float, amounts: list[float], days: list[int] | None, **kw: Any):
    rs = load_ruleset(pid, account_size=size)
    return replay(rs, amounts, return_scaled=False, days=days, record=True, **kw)


def daily_floors(out) -> list[float | None]:
    return [r.daily_floor for r in out.trace]


def max_floors(out) -> list[float | None]:
    return [r.max_loss_floor for r in out.trace]


def test_eleven_firm_profiles_exist() -> None:
    assert len(FIRM_PROFILES) == 11


# --- FTMO (S1) -------------------------------------------------------------------------


def test_t1_ftmo_daily_floor_example() -> None:
    # 100k: day 1 floor 95,000; midnight balance 102,000 -> 97,000; 101,000 -> 96,000
    out = run("ftmo_2step", 100_000, [2000.0, -1000.0, 10.0], [1, 2, 3])
    assert daily_floors(out) == pytest.approx([95_000, 97_000, 96_000])


def test_t1_t2_ftmo_breach_is_strictly_below() -> None:
    assert run("ftmo_2step", 100_000, [2000.0, -5000.0], [1, 2]).status == "incomplete"
    assert run("ftmo_2step", 100_000, [2000.0, -5000.01], [1, 2]).rule == "daily_loss"
    assert run("ftmo_2step", 100_000, [-10_000.0], None).status == "incomplete"  # at 90,000
    assert run("ftmo_2step", 100_000, [-10_000.01], None).rule == "max_loss"


def test_t3_ftmo_1step_eod_trailing_example() -> None:
    # midnight balances 104,000 then 103,000 -> floors 90,000, 94,000, 94,000; never decreases
    out = run("ftmo_1step", 100_000, [4000.0, -1000.0, 10.0], [1, 2, 3])
    assert max_floors(out) == pytest.approx([90_000, 94_000, 94_000])


def test_t4_ftmo_instant_closed_balance_trailing_example() -> None:
    # 50k: before any trade 45,000; after +600 -> 45,600; after -300 still 45,600
    out = run("ftmo_instant", 50_000, [600.0, -300.0], [1, 1])
    assert max_floors(out) == pytest.approx([45_600, 45_600])
    assert run("ftmo_instant", 50_000, [-5000.0], None).status == "incomplete"  # at 45,000


def test_t5_ftmo_1step_consistency_is_a_pass_condition() -> None:
    # day P&L +6,000, -2,000, +4,000, +2,000: total 10,000 (target) but best day = 60% > 50%
    amounts, days = [6000.0, -2000.0, 4000.0, 2000.0], [1, 2, 3, 4]
    out = run("ftmo_1step", 100_000, amounts, days)
    assert out.status == "incomplete" and out.rule is None  # not a breach
    assert out.phases[0].target_reached_blocked == "consistency"
    # one more +2,000 day: total 12,000, best day 50% -> passes (the source's "at least 12,000")
    out2 = run("ftmo_1step", 100_000, [*amounts, 2000.0], [*days, 5])
    assert (out2.status, out2.event) == ("passed", 4)


def test_t6_ftmo_trading_days_count_opened_positions() -> None:
    # 4 closes on 4 days, but positions opened on only 3 distinct days -> min 4 days not met
    amounts, days, opened = [3000.0, 3000.0, 3000.0, 1500.0], [1, 2, 3, 4], [1, 2, 3, 3]
    out = run("ftmo_2step", 100_000, amounts, days, open_days=opened)
    assert out.status == "incomplete"
    assert out.phases[0].target_reached_blocked == "min_trading_days"
    by_close = load_ruleset("ftmo_2step", 100_000).model_copy(
        update={"trading_day_counts": "closed"}
    )
    out2 = replay(by_close, amounts, False, days=days, open_days=opened)
    assert out2.phases[0].status == "passed"


# --- Breakout (S3, S5, S6) -----------------------------------------------------------------


def test_t7_breakout_daily_floor_example_and_equality_breaches() -> None:
    # balance 105,000 at 00:30 UTC -> floor 101,850; reaching it is a breach
    ok = run("breakout_classic", 100_000, [5000.0, -3149.99], [1, 2])
    assert ok.status == "incomplete"
    assert daily_floors(ok)[1] == pytest.approx(101_850)
    assert run("breakout_classic", 100_000, [5000.0, -3150.0], [1, 2]).rule == "daily_loss"


@pytest.mark.parametrize(
    ("pid", "dd"), [("breakout_classic", 6), ("breakout_pro", 5), ("breakout_turbo", 3)]
)
def test_t8_breakout_static_floor_breaches_at_the_floor(pid: str, dd: int) -> None:
    loss = dd * 1000.0  # 100k account
    assert run(pid, 100_000, [-loss], None).rule == "max_loss"
    assert run(pid, 100_000, [-(loss - 0.01)], None).status == "incomplete"


# --- FundingPips (S9-S11) ---------------------------------------------------------------------


def test_t10_fundingpips_daily_baseline_example() -> None:
    # balance baseline 100,000, 3% -> equity may not drop to 97,000
    assert run("fundingpips_1step_flex_3pct", 100_000, [-3000.0], [1]).rule == "daily_loss"
    assert run("fundingpips_1step_flex_3pct", 100_000, [-2999.99], [1]).status == "incomplete"
    # next day baseline 105,000 -> 3% = 3,150
    out = run("fundingpips_1step_flex_3pct", 100_000, [5000.0, -3150.0], [1, 2])
    assert out.rule == "daily_loss"


def test_t11_fundingpips_zero_trailing_and_lock_example() -> None:
    # peak 102,000 -> floor 97,000
    assert max_floors(run("fundingpips_zero", 100_000, [2000.0], None)) == pytest.approx([97_000])
    assert run("fundingpips_zero", 100_000, [2000.0, -5000.0], None).rule == "max_loss"
    # peak 105,000 -> locks at 100,000 and stays there at 110,000
    out = run("fundingpips_zero", 100_000, [5000.0, 5000.0], None)
    assert max_floors(out) == pytest.approx([100_000, 100_000])
    assert run("fundingpips_zero", 100_000, [5000.0, 5000.0, -9999.99], None).status == (
        "incomplete"
    )
    assert run("fundingpips_zero", 100_000, [5000.0, 5000.0, -10_000.0], None).rule == "max_loss"


def test_t13_fundingpips_zero_consistency_is_a_reward_condition() -> None:
    # source example on a 10k account: best day 520 of 3,500 = 14.86% -> met; never a breach
    pnl = [518, 497, 508, 459, 492, 520, 506]
    weekdays = [0, 1, 2, 3, 4, 7, 8]  # Mon-Fri then Mon-Tue (Zero forbids weekend holds)
    specs = [
        Spec("win", notional=1000.0, move=p / 10, at=T0 + timedelta(days=d, hours=10))
        for p, d in zip(pnl, weekdays, strict=True)
    ]
    r = evaluate(
        session(specs, balance=10_000.0),
        load_ruleset("fundingpips_zero"),
        sizing="raw_dollars",
        paths=50,
    )
    cons = next(c for c in r.conditions if c.name == "consistency")
    assert cons.kind == "reward_condition" and cons.met is True and cons.limit == 15
    assert cons.value is not None and cons.value.value == pytest.approx(100 * 520 / 3500)
    assert r.status == "incomplete" and r.breach is None
    assert "max_open_risk" in r.not_evaluable and "news_trading" in r.not_evaluable


def test_t14_fundingpips_zero_profitable_days_window() -> None:
    # 6 days with >= 0.25% (250 on 100k) in the first 30-day window, then a trade on day 31
    six = run("fundingpips_zero", 100_000, [300.0] * 6 + [10.0], [1, 2, 3, 4, 5, 6, 31])
    assert (six.rule, six.value_pct) == ("profitable_days", 6.0)
    seven = run("fundingpips_zero", 100_000, [300.0] * 7 + [10.0], [1, 2, 3, 4, 5, 6, 7, 31])
    assert seven.status == "incomplete"
    # 249.99 does not qualify
    short = run(
        "fundingpips_zero", 100_000, [300.0] * 6 + [249.99, 10.0], [1, 2, 3, 4, 5, 6, 7, 31]
    )
    assert short.rule == "profitable_days"


def test_t15_fundingpips_min_days_depend_on_daily_option() -> None:
    # 8% reached on day 2: the 5%-daily profile needs 3 trading days, the 3%-daily one none
    amounts, days = [5000.0, 3000.0, 10.0], [1, 2, 3]
    five = run("fundingpips_2step_standard_5pct", 100_000, amounts[:2], days[:2])
    assert five.phases[0].status == "in_progress"
    assert five.phases[0].target_reached_blocked == "min_trading_days"
    assert run("fundingpips_2step_standard_5pct", 100_000, amounts, days).phases[0].status == (
        "passed"
    )
    three = run("fundingpips_2step_standard_3pct", 100_000, [5000.0, 3000.0], [1, 2])
    assert three.phases[0].status == "passed"


# --- all profiles -----------------------------------------------------------------------------


def _utc(*a: int) -> datetime:
    return datetime(*a, tzinfo=UTC)


def test_t16_daily_reset_across_dst_and_custom_reset_time() -> None:
    zero = timedelta(0)
    prague, athens = ZoneInfo("Europe/Prague"), ZoneInfo("Europe/Athens")
    # Prague: CET (UTC+1) before 29 Mar 2026 01:00 UTC, CEST (UTC+2) after
    assert trading_day(_utc(2026, 3, 27, 22, 59), prague, zero).isoformat() == "2026-03-27"
    assert trading_day(_utc(2026, 3, 27, 23, 0), prague, zero).isoformat() == "2026-03-28"
    assert trading_day(_utc(2026, 3, 29, 21, 59), prague, zero).isoformat() == "2026-03-29"
    assert trading_day(_utc(2026, 3, 29, 22, 0), prague, zero).isoformat() == "2026-03-30"
    # Athens (FundingPips platform time, A1): UTC+3 summer -> UTC+2 after 25 Oct 2026
    assert trading_day(_utc(2026, 10, 24, 21, 0), athens, zero).isoformat() == "2026-10-25"
    assert trading_day(_utc(2026, 10, 25, 21, 59), athens, zero).isoformat() == "2026-10-25"
    assert trading_day(_utc(2026, 10, 25, 22, 0), athens, zero).isoformat() == "2026-10-26"
    # Breakout: day boundary at 00:30 UTC
    half = timedelta(minutes=30)
    assert trading_day(_utc(2026, 1, 5, 0, 29), UTC, half).isoformat() == "2026-01-04"
    assert trading_day(_utc(2026, 1, 5, 0, 30), UTC, half).isoformat() == "2026-01-05"


def test_t17_deterministic_and_versioned() -> None:
    specs = [
        Spec("win" if k % 3 else "loss", at=T0 + timedelta(days=k, hours=9)) for k in range(20)
    ]
    s = session(specs, balance=10_000.0)
    rs = load_ruleset("ftmo_2step")
    a = evaluate(s, rs, paths=100).model_dump(exclude={"generated_at"})
    b = evaluate(s, rs, paths=100).model_dump(exclude={"generated_at"})
    assert a == b
    assert a["ruleset_id"] == "ftmo_2step" and a["ruleset_version"] == 1


@pytest.mark.parametrize("pid", FIRM_PROFILES)
def test_t18_firm_profiles_carry_notice_and_verification(pid: str) -> None:
    rs = load_ruleset(pid)
    p = rs.provenance
    assert p is not None
    assert (
        p.notice == f"Independent practice simulation. Not affiliated with or endorsed by {p.firm}."
    )
    assert p.verified_on == "2026-11-26" and p.sources
    specs = [Spec("win", at=T0 + timedelta(days=k, hours=9)) for k in range(3)]
    r = evaluate(session(specs, balance=10_000.0), rs, paths=20)
    assert r.notes[0] == p.notice
    assert r.provenance is not None and r.provenance.firm == p.firm
