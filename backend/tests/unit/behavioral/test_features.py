"""Behavioral features: (a) hand-computed fixture, (b) injected pattern, (c) insufficient data.

Expected values in (a) are worked out by hand in the comments.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from quorum.engine.behavioral import features as feat
from quorum.engine.context import build_context
from quorum.synthetic import SynthConfig, generate_session
from tests.builders import T0, Spec, ctx

L, W = "loss", "win"


def synth(pattern: str | None, n: int = 300, seed: int = 21, balance: float = 10_000):
    patterns = frozenset({pattern}) if pattern else frozenset()
    return build_context(
        generate_session(
            SynthConfig(n_trades=n, seed=seed, patterns=patterns, starting_balance=balance)
        )
    )


def val(result) -> float:
    assert result.measured.status == "computed", result.measured.reason
    return result.measured.value


def alternating(n_pairs: int, gap_after_loss: float, gap_after_win: float) -> list[Spec]:
    """L, W, L, W ... ; `gap` is set on the trade that FOLLOWS each outcome."""
    specs: list[Spec] = []
    prev = None
    for k in range(2 * n_pairs):
        outcome = L if k % 2 == 0 else W
        gap = 60.0 if prev is None else (gap_after_loss if prev == L else gap_after_win)
        specs.append(Spec(outcome, gap=gap))
        prev = outcome
    return specs


# --- F01 -------------------------------------------------------------------------


def test_f01_hand() -> None:
    # 9 losses each followed by an entry 5 min later; 8 wins (last trade excluded) followed
    # after 60 min. tau = min(15, p25(60...)) = 15. F01 = 9/9 - 0/8 = 1.0
    c = ctx(alternating(9, gap_after_loss=5, gap_after_win=60))
    r = feat.f01_post_loss_reentry(c)
    assert c.tau_min == 15
    assert val(r) == pytest.approx(1.0)
    assert r.components["after_losses"].value == 1.0
    assert r.components["after_wins"].value == 0.0
    assert len(r.measured.evidence_refs) == 9


def test_f01_hand_half() -> None:
    # Post-loss gaps alternate 5 / 60 minutes: 5 of 9 fast -> 5/9 - 0 = 0.556
    specs = alternating(9, gap_after_loss=60, gap_after_win=60)
    for idx, k in enumerate(range(1, 18, 2)):
        specs[k].gap = 5 if idx % 2 == 0 else 60
    assert val(feat.f01_post_loss_reentry(ctx(specs))) == pytest.approx(5 / 9)


def test_f01_injected() -> None:
    assert val(feat.f01_post_loss_reentry(synth("revenge"))) > 0.6
    assert abs(val(feat.f01_post_loss_reentry(synth(None)))) < 0.1


def test_f01_insufficient_and_no_timing() -> None:
    r = feat.f01_post_loss_reentry(ctx(alternating(4, 5, 60)))
    assert r.measured.status == "insufficient_data"
    assert "needs 4 more losses" in (r.measured.reason or "")
    r2 = feat.f01_post_loss_reentry(ctx(alternating(9, 5, 60), missing_open=True))
    assert r2.measured.status == "not_computable"


# --- F02 -------------------------------------------------------------------------


def test_f02_hand() -> None:
    # Pattern L W W repeated 10x; the entry right after each loss is sized 3000, all else 1000.
    # Rolling median of previous 10 stays 1000, so post-loss entries are >= 1.5x baseline and
    # post-win entries never are. Eligible losses = those whose next entry has a baseline (>=3
    # prior entries): losses at 3,6,...,27 -> 9. F02 = 9/9 - 0 = 1.0
    specs = []
    for k in range(30):
        outcome = L if k % 3 == 0 else W
        notional = 3000.0 if k % 3 == 1 else 1000.0
        specs.append(Spec(outcome, notional=notional))
    r = feat.f02_post_loss_size_step_up(ctx(specs))
    assert val(r) == pytest.approx(1.0)
    assert r.components["after_losses"].n_obs == 9


def test_f02_injected() -> None:
    assert val(feat.f02_post_loss_size_step_up(synth("revenge"))) > 0.4
    assert abs(val(feat.f02_post_loss_size_step_up(synth(None)))) < 0.1


def test_f02_insufficient() -> None:
    assert feat.f02_post_loss_size_step_up(ctx(alternating(3, 5, 60))).measured.value is None


# --- F03 -------------------------------------------------------------------------


def test_f03_hand() -> None:
    # 9 losses; the entries after the first 8 losses: 6 same side within 5 min, 2 opposite side.
    # Last loss (index 16) has a following win at 60 min -> not fast. F03 = 6/9.
    specs = alternating(9, gap_after_loss=5, gap_after_win=60)
    for idx, k in enumerate(range(1, 17, 2)):
        if idx >= 6:
            specs[k].side = "short"
    specs[17].gap = 60
    assert val(feat.f03_same_direction_reentry(ctx(specs))) == pytest.approx(6 / 9)


def test_f03_injected() -> None:
    assert val(feat.f03_same_direction_reentry(synth("revenge"))) > 0.5
    assert val(feat.f03_same_direction_reentry(synth(None))) < 0.05


def test_f03_insufficient() -> None:
    assert feat.f03_same_direction_reentry(ctx(alternating(3, 5, 60))).measured.value is None


# --- F04 / F05 -------------------------------------------------------------------


def test_f04_hand() -> None:
    # Five 2-loss streaks separated by wins. Streaks 1-3: sizes 1000 -> 1300 (>=1.25x);
    # streaks 4-5: 1000 -> 1100. F04 = 3/5 = 0.6
    specs = []
    for k in range(5):
        second = 1300.0 if k < 3 else 1100.0
        specs += [Spec(W), Spec(L, notional=1000.0), Spec(L, notional=second)]
    r = feat.f04_loss_streak_escalation(ctx(specs))
    assert val(r) == pytest.approx(0.6)
    assert r.measured.n_obs == 5


def test_f04_injected() -> None:
    assert val(feat.f04_loss_streak_escalation(synth("escalation"))) > 0.8
    assert val(feat.f04_loss_streak_escalation(synth(None))) < 0.25


def test_f04_insufficient() -> None:
    specs = [Spec(W), Spec(L), Spec(L)] * 2
    assert feat.f04_loss_streak_escalation(ctx(specs)).measured.status == "insufficient_data"


def test_spearman_hand() -> None:
    import numpy as np

    assert feat._spearman(np.array([1.0, 2, 3]), np.array([1.0, 4, 9])) == pytest.approx(1.0)
    # ranks x = [1.5, 1.5, 3], y = [1, 2, 3] -> 1.5 / sqrt(1.5 * 2) = 0.8660
    assert feat._spearman(np.array([1.0, 1, 2]), np.array([1.0, 2, 3])) == pytest.approx(
        0.8660, 1e-4
    )


def test_f05_injected() -> None:
    assert val(feat.f05_streak_size_sensitivity(synth("escalation"))) < -0.4
    assert abs(val(feat.f05_streak_size_sensitivity(synth(None)))) < 0.15


def test_f05_insufficient_and_constant() -> None:
    r = feat.f05_streak_size_sensitivity(ctx(alternating(5, 60, 60)))
    assert r.measured.status == "insufficient_data"
    flat = feat.f05_streak_size_sensitivity(ctx(alternating(20, 60, 60)))
    assert flat.measured.status == "not_computable"  # sizes never vary


# --- F06 -------------------------------------------------------------------------


def test_f06_hand() -> None:
    # 10 days: 8 days with 2 trades, one day with 5, one with 6. median = 2, burst >= 4 -> 2/10
    specs = []
    for day, count in enumerate([2] * 8 + [5, 6]):
        for k in range(count):
            at = T0 + timedelta(days=day, hours=1 + k)
            specs.append(Spec(W if k % 2 else L, at=at, hold=10))
    r = feat.f06_activity_burstiness(ctx(specs))
    assert val(r) == pytest.approx(0.2)
    assert r.components["median_trades_per_day"].value == 2


def test_f06_injected() -> None:
    assert val(feat.f06_activity_burstiness(synth("overtrading"))) > 0.15
    assert val(feat.f06_activity_burstiness(synth(None))) < 0.1


def test_f06_insufficient() -> None:
    assert feat.f06_activity_burstiness(ctx(alternating(2, 60, 60))).measured.value is None


# --- F07 -------------------------------------------------------------------------


def test_f07_hand() -> None:
    # 10 wins with gross +10 (qty 10, move 1) and 10 losses; fees 1 each -> 20 / 100 = 0.2
    specs = [Spec(o, fees=1.0) for o in [W, L] * 10]
    assert val(feat.f07_fee_drag(ctx(specs))) == pytest.approx(0.2)


def test_f07_injected() -> None:
    assert val(feat.f07_fee_drag(synth("overtrading"))) > val(feat.f07_fee_drag(synth(None))) + 0.05


def test_f07_insufficient_and_no_fees() -> None:
    few = feat.f07_fee_drag(ctx([Spec(W, fees=1.0)] * 5))
    assert few.measured.status == "insufficient_data"
    none = feat.f07_fee_drag(ctx([Spec(W)] * 30))
    assert none.measured.status == "not_computable"


# --- F08 / F09 -------------------------------------------------------------------


def test_f08_hand() -> None:
    # losers held 90 min, winners 30 min -> 3.0
    specs = [Spec(L, hold=90) for _ in range(10)] + [Spec(W, hold=30) for _ in range(10)]
    r = feat.f08_hold_time_asymmetry(ctx(specs))
    assert val(r) == pytest.approx(3.0)
    assert r.components["median_loser_hold_min"].value == pytest.approx(90)


def test_f08_injected() -> None:
    assert val(feat.f08_hold_time_asymmetry(synth("loss_holding"))) > 2.0
    assert val(feat.f08_hold_time_asymmetry(synth(None))) == pytest.approx(1.0, abs=0.3)


def test_f08_insufficient_and_no_timing() -> None:
    assert feat.f08_hold_time_asymmetry(ctx([Spec(L), Spec(W)] * 3)).measured.value is None
    specs = [Spec(L)] * 10 + [Spec(W)] * 10
    assert feat.f08_hold_time_asymmetry(ctx(specs, missing_open=True)).measured.status == (
        "not_computable"
    )


def test_f09_hand_in_r_and_percent() -> None:
    # wins move 2 (= +2R), losses move 1 (= -1R) -> 2.0, unit R
    specs = [Spec(W, move=2.0), Spec(L, move=1.0)] * 10
    r = feat.f09_payoff_asymmetry(ctx(specs))
    assert val(r) == pytest.approx(2.0)
    assert r.measured.unit == "ratio (R)"
    # without stops: +2% vs -1% of notional -> 2.0, unit % notional
    specs = [Spec(W, move=2.0, stop=False), Spec(L, move=1.0, stop=False)] * 10
    r2 = feat.f09_payoff_asymmetry(ctx(specs))
    assert val(r2) == pytest.approx(2.0)
    assert r2.measured.unit == "ratio (% of notional)"


def test_f09_injected() -> None:
    assert val(feat.f09_payoff_asymmetry(synth("loss_holding"))) < val(
        feat.f09_payoff_asymmetry(synth(None))
    )


def test_f09_insufficient() -> None:
    assert feat.f09_payoff_asymmetry(ctx([Spec(W), Spec(L)] * 4)).measured.value is None


# --- F10 -------------------------------------------------------------------------


def test_f10_hand() -> None:
    # 15 losses, stop 1 point away: 5 exit 3 points away (beyond), 10 exit at the stop -> 1/3
    specs = [Spec(L, move=3.0) for _ in range(5)] + [Spec(L, move=1.0) for _ in range(10)]
    r = feat.f10_stop_discipline(ctx(specs))
    assert val(r) == pytest.approx(1 / 3)
    assert r.components["stop_usage_rate"].value == 1.0
    assert len(r.measured.evidence_refs) == 5


def test_f10_injected() -> None:
    assert val(feat.f10_stop_discipline(synth("loss_holding"))) > 0.4
    assert val(feat.f10_stop_discipline(synth(None))) < 0.05


def test_f10_insufficient_and_no_stops() -> None:
    assert feat.f10_stop_discipline(ctx([Spec(L)] * 5)).measured.status == "insufficient_data"
    no_stops = feat.f10_stop_discipline(ctx([Spec(L, stop=False)] * 20))
    assert no_stops.measured.status == "not_computable"


# --- F11 -------------------------------------------------------------------------


def test_f11_hand() -> None:
    # sizes alternate 500 / 1500 over 20 trades: mean 1000, sd = 500*sqrt(20/19) -> CV 0.51299
    specs = [Spec(W if k % 2 else L, notional=500.0 if k % 2 else 1500.0) for k in range(20)]
    assert val(feat.f11_sizing_instability(ctx(specs))) == pytest.approx(0.51299, abs=1e-4)


def test_f11_injected() -> None:
    assert val(feat.f11_sizing_instability(synth("escalation"))) > 2 * val(
        feat.f11_sizing_instability(synth(None))
    )


def test_f11_insufficient() -> None:
    assert feat.f11_sizing_instability(ctx([Spec(W)] * 5)).measured.value is None


# --- F12 -------------------------------------------------------------------------


def test_f12_hand() -> None:
    # 10 trades with one add each, 6 of the adds underwater -> 0.6
    specs = [Spec(L, adds=1, adds_uw=1 if k < 6 else 0) for k in range(10)]
    assert val(feat.f12_averaging_down(ctx(specs))) == pytest.approx(0.6)


def test_f12_injected() -> None:
    assert val(feat.f12_averaging_down(synth("loss_holding"))) > 0.6
    assert val(feat.f12_averaging_down(synth(None))) < 0.35


def test_f12_insufficient_and_no_adds() -> None:
    few = feat.f12_averaging_down(ctx([Spec(L, adds=1, adds_uw=1)] * 3))
    assert few.measured.status == "insufficient_data"
    assert feat.f12_averaging_down(ctx([Spec(L)] * 10)).measured.status == "not_computable"


# --- F15 -------------------------------------------------------------------------


def test_f15_hand() -> None:
    # hold 30 + gap 30 -> entries every 60 min; 11 trades -> 10 intervals, median 60
    specs = [Spec(W if k % 2 else L, gap=30, hold=30) for k in range(11)]
    assert val(feat.f15_selectivity(ctx(specs))) == pytest.approx(60.0)


def test_f15_injected() -> None:
    assert val(feat.f15_selectivity(synth("overtrading"))) < val(feat.f15_selectivity(synth(None)))


def test_f15_insufficient() -> None:
    assert feat.f15_selectivity(ctx([Spec(W)] * 5)).measured.value is None


# --- F18 -------------------------------------------------------------------------


def test_f18_hand() -> None:
    # Balance 1000. Three 1000-notional trades lose 5 points (-50 each) -> equity 850 (dd 15%).
    # Then 8 entries of 500 notional (each loses 5 more, so dd stays > 10%).
    # baselines (median of previous <=10 sizes): 1000,1000,1000,750,500,500,500,500
    # ratios: .5,.5,.5,.667,1,1,1,1 -> median of 8 = (0.6667 + 1) / 2 = 0.8333
    specs = [Spec(L, notional=1000.0, move=5.0) for _ in range(3)]
    specs += [Spec(L, notional=500.0, move=1.0) for _ in range(8)]
    r = feat.f18_post_drawdown_size(ctx(specs, balance=1000.0))
    assert val(r) == pytest.approx(0.8333, abs=1e-3)
    assert r.measured.n_obs == 8


def test_f18_injected() -> None:
    # Small balance so drawdowns > 10% happen; escalation sizes up while down.
    esc = feat.f18_post_drawdown_size(synth("escalation", balance=150))
    clean = feat.f18_post_drawdown_size(synth(None, balance=150))
    assert val(esc) > 1.5
    assert val(clean) == pytest.approx(1.0, abs=0.15)


def test_f18_insufficient_and_no_balance() -> None:
    r = feat.f18_post_drawdown_size(ctx([Spec(W)] * 10, balance=1000.0))
    assert r.measured.status == "insufficient_data"
    assert feat.f18_post_drawdown_size(ctx([Spec(W)] * 10)).measured.status == "not_computable"


def test_all_features_deterministic() -> None:
    a = [r.model_dump() for r in feat.compute_features(synth("revenge", n=120))]
    b = [r.model_dump() for r in feat.compute_features(synth("revenge", n=120))]
    assert a == b


def test_synthetic_origin_propagates() -> None:
    for r in feat.compute_features(synth("revenge", n=120)):
        assert r.measured.data_origin == "synthetic"


def test_vectorized_spearman_and_cv_match_scalar() -> None:
    import numpy as np

    rng = np.random.default_rng(1)
    x = rng.integers(-3, 4, size=(50, 30)).astype(float)  # many ties
    y = rng.normal(size=(50, 30))
    rows = feat._spearman_rows(x, y)
    np.testing.assert_allclose(rows, [feat._spearman(x[i], y[i]) for i in range(50)])
    z = rng.uniform(1, 5, size=(50, 20))
    np.testing.assert_allclose(feat._cv_rows(z), [feat._cv(z[i]) for i in range(50)])
