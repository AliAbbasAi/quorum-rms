"""Progress layer (PD-4, D-042): awards by hand from a scripted session, levels, streaks, badges."""

from __future__ import annotations

import pytest

from quorum.progress import (
    ASIDE_CAP,
    RunInput,
    RunResult,
    level_of,
    level_start,
    run_progress,
    score_run,
    summarize,
)
from quorum.schemas.canonical import CanonicalSession
from quorum.sim.engine import DecisionIn, decide, new_state
from quorum.sim.finalize import finalize
from quorum.sim.scenario import ScenarioSpec, build_context_for
from tests.market_fixture import btc_bars

BARS = btc_bars()


def scripted(stop: bool) -> CanonicalSession:
    """Enter long when flat: a 0.5 ATR stop and 1R target, or none and a manual exit."""
    spec = ScenarioSpec(
        scenario_id="prog", symbol="BTCUSDT", start_ms=int(BARS.open_time[0]), seed=1
    )
    bars = BARS.between(spec.start_ms, spec.end_ms)
    ctx = build_context_for(spec, bars)
    st = new_state("prog", spec, 10_000.0)
    clock = spec.start_ms
    held = 0
    while st.status == "active":
        if st.position is None:
            held = 0
            d = DecisionIn(
                action="ENTER_LONG",
                size_pct_equity=50,
                stop_atr_mult=0.5 if stop else None,
                target_r=1 if stop else None,
            )
        else:
            held += 1  # without a stop, exit by hand after three points
            d = DecisionIn(action="EXIT" if not stop and held >= 3 else "HOLD")
        clock += 5_000
        if st.dp is not None and st.dp.shown_at_ms is None:
            st.dp.shown_at_ms = clock - 1_000
        st = decide(st, bars, ctx, d, now_ms=clock)
    return finalize(st, bars, data_origin="synthetic")


@pytest.fixture(scope="module")
def with_stops() -> CanonicalSession:
    return scripted(True)


def test_stop_awards_match_a_hand_count(with_stops: CanonicalSession) -> None:
    r = score_run(RunInput("a", with_stops, breached=False, profile_id=None))
    trades = [t for t in with_stops.trades if not t.is_forced_close]
    by_hand = sum(
        1 for t in trades if t.stop_price is not None and t.exit_reason in ("stop", "target")
    )
    assert by_hand > 0
    stop = next(a for a in r.awards if a.kind == "stop")
    assert (stop.count, stop.points) == (by_hand, 10 * by_hand)
    assert all(a.kind != "limits" for a in r.awards)  # no prop profile: no limits award
    assert r.xp == sum(a.points for a in r.awards)


def test_no_stop_breaks_the_streak_and_earns_no_stop_points() -> None:
    r = score_run(RunInput("b", scripted(False), breached=False, profile_id=None))
    assert all(a.kind != "stop" for a in r.awards)
    assert r.respected and all(f is False for f in r.respected)


def test_the_session_reenters_right_after_losses_so_it_is_not_calm(
    with_stops: CanonicalSession,
) -> None:
    # the script enters at the very next decision point after every exit
    r = score_run(RunInput("c", with_stops, breached=False, profile_id=None))
    if any(t.outcome == "loss" for t in with_stops.trades):
        assert r.calm is False
        assert all(a.kind != "calm" for a in r.awards)


def test_limits_award_needs_a_profile_no_breach_and_a_trade(with_stops: CanonicalSession) -> None:
    ok = score_run(RunInput("d", with_stops, breached=False, profile_id="ftmo_2step"))
    assert any(a.kind == "limits" and a.points == 25 for a in ok.awards)
    broke = score_run(RunInput("e", with_stops, breached=True, profile_id="ftmo_2step"))
    assert all(a.kind != "limits" for a in broke.awards)


def test_levels() -> None:
    assert [level_of(x) for x in (0, 49, 50, 199, 200, 450)] == [1, 1, 2, 2, 3, 4]
    assert [level_start(n) for n in (1, 2, 3, 4)] == [0, 50, 200, 450]


def test_streaks_badges_and_run_progress() -> None:
    a = RunResult("r1", [], 40, [True, True, None, True], True)
    b = RunResult("r2", [], 30, [False, True], False)
    c = RunResult("r3", [], 0, [], None)
    p = summarize([a, b, c])
    assert p.xp == 70 and p.level == 2 and p.level_start == 50 and p.next_level_at == 200
    stops = next(s for s in p.streaks if s.id == "stops")
    assert (stops.current, stops.best) == (1, 3)  # None neither extends nor breaks
    calm = next(s for s in p.streaks if s.id == "calm")
    assert (calm.current, calm.best) == (0, 1)
    badges = {x.id: x.earned for x in p.badges}
    assert badges == {
        "first_stop": True,
        "ten_stops": False,
        "five_calm": False,
        "inside_limits": False,
    }
    rp = run_progress([a, b, c], "r2")
    assert rp is not None and (rp.xp_before, rp.xp_after, rp.level_before, rp.level_after) == (
        40,
        70,
        1,
        2,
    )
    assert len(rp.notes) == 2  # both streaks restart, said calmly
    assert run_progress([a], "nope") is None
    assert ASIDE_CAP == 20
