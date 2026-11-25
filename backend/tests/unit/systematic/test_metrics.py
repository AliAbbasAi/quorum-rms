"""Systematic metrics: hand-computed fixtures (worked in comments) + insufficient data.

Builder conventions: entry 100, stop 99 (1R = 1 point), quantity = notional / 100,
so with the default notional 1000 a move of 1 point = 10 currency units = 1R.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from quorum.engine.context import build_context
from quorum.engine.systematic import metrics as sm
from quorum.synthetic import SynthConfig, generate_session
from tests.builders import T0, Spec, ctx

L, W = "loss", "win"


def val(r) -> float:
    assert r.measured.status == "computed", r.measured.reason
    return r.measured.value


def test_s01_win_rate() -> None:
    r = sm.s01_win_rate(ctx([Spec(W)] * 12 + [Spec(L)] * 8))
    assert val(r) == pytest.approx(0.6)
    assert r.measured.ci95 is not None and r.measured.ci95.method == "wilson"
    assert sm.s01_win_rate(ctx([Spec(W)] * 3)).measured.status == "insufficient_data"


def test_s02_matches_f09() -> None:
    specs = [Spec(W, move=2.0), Spec(L, move=1.0)] * 10
    assert val(sm.s02_payoff(ctx(specs))) == pytest.approx(2.0)


def test_s03_expectancy_r_and_quote() -> None:
    # +2R and -1R alternating -> mean 0.5R; in USDT +20 / -10 -> 5.0
    r = sm.s03_expectancy(ctx([Spec(W, move=2.0), Spec(L, move=1.0)] * 10))
    assert val(r) == pytest.approx(0.5)
    assert r.measured.unit == "R per trade"
    assert r.components["expectancy_quote"].value == pytest.approx(5.0)
    no_stop = sm.s03_expectancy(ctx([Spec(W, move=2.0, stop=False), Spec(L, stop=False)] * 10))
    assert no_stop.measured.unit == "USDT per trade"
    assert val(no_stop) == pytest.approx(5.0)
    assert sm.s03_expectancy(ctx([Spec(W)] * 4)).measured.status == "insufficient_data"


def test_s04_edge_confidence() -> None:
    # +3R / -1R: mean 1.0, SE ~0.37 -> 95% interval excludes zero
    good = sm.s04_edge_confidence(ctx([Spec(W, move=3.0), Spec(L)] * 15))
    assert val(good) > 0.95
    assert "excludes zero" in good.notes[0]
    bad = sm.s04_edge_confidence(ctx([Spec(L)] * 30))
    assert val(bad) == 0.0
    few = sm.s04_edge_confidence(ctx([Spec(W)] * 20))
    assert few.measured.status == "insufficient_data"


def test_s05_profit_factor() -> None:
    # gross profit 10 x 20 = 200, gross loss 10 x 10 = 100 -> 2.0
    assert val(sm.s05_profit_factor(ctx([Spec(W, move=2.0), Spec(L)] * 10))) == pytest.approx(2)
    r = sm.s05_profit_factor(ctx([Spec(W)] * 12))
    assert r.measured.status == "not_computable"


def test_s06_max_drawdown() -> None:
    # balance 1000: +20 +20 (peak 1040), -10 x3 (1010), then 5 wins.
    # max drawdown 30 abs; 30 / 1040 = 2.8846 %
    specs = [Spec(W, move=2.0)] * 2 + [Spec(L)] * 3 + [Spec(W)] * 5
    r = sm.s06_max_drawdown(ctx(specs, balance=1000.0))
    assert r.components["max_drawdown_abs"].value == pytest.approx(30.0)
    assert val(r) == pytest.approx(100 * 30 / 1040)
    assert r.measured.kind == "observed_finding"
    no_bal = sm.s06_max_drawdown(ctx(specs))
    assert val(no_bal) == pytest.approx(30.0) and no_bal.measured.unit == "USDT"


def test_s07_losing_streak() -> None:
    outcomes = [W, L, L, L, W, W, L, W, L, W, W, L]
    r = sm.s07_losing_streak(ctx([Spec(o) for o in outcomes]))
    assert val(r) == 3
    exp = r.components["expected_max_if_random_order"]
    assert exp.kind == "model_prediction" and 1.0 < (exp.value or 0) < 5.0
    again = sm.s07_losing_streak(ctx([Spec(o) for o in outcomes]))
    assert again.model_dump() == r.model_dump()  # seeded shuffles


def test_s08_risk_per_trade() -> None:
    # risk = 1 point x qty 10 = 10. Alternating +10/-10 -> equity at open 1000 or 1010.
    # 10 opens at 1000 (1.0%) and 10 at 1010 (0.990%) -> median = (0.990099 + 1.0) / 2
    r = sm.s08_risk_per_trade(ctx([Spec(W), Spec(L)] * 10, balance=1000.0))
    assert val(r) == pytest.approx((100 * 10 / 1010 + 1.0) / 2)
    assert sm.s08_risk_per_trade(ctx([Spec(W)] * 20)).measured.status == "not_computable"


def test_s09_risk_of_ruin_extremes() -> None:
    always_lose = ctx([Spec(L, move=2.0)] * 30, balance=1000.0)  # -20 per trade, -2%..
    r = sm.s09_risk_of_ruin(always_lose)
    assert val(r) == 1.0
    assert r.measured.kind == "model_prediction"
    assert sm.s09_risk_of_ruin(ctx([Spec(W)] * 30, balance=1000.0)).measured.value == 0.0
    assert sm.s09_risk_of_ruin(ctx([Spec(W)] * 30)).measured.status == "not_computable"
    few = sm.s09_risk_of_ruin(ctx([Spec(W)] * 10, balance=1000.0))
    assert few.measured.status == "insufficient_data"


def test_s10_stability_constant_results() -> None:
    r = sm.s10_expectancy_stability(ctx([Spec(W)] * 40))
    assert val(r) == pytest.approx(0.0, abs=1e-12)
    assert r.components["sign_flips"].value == 0
    assert r.components["share_positive_windows"].value == 1.0
    assert sm.s10_expectancy_stability(ctx([Spec(W)] * 39)).measured.status == ("insufficient_data")


def test_s11_model_consistency() -> None:
    even = sm.s11_model_consistency(ctx([Spec(W, tag="a"), Spec(L, tag="b")] * 15))
    assert val(even) == pytest.approx(0.0, abs=1e-12)  # two setups, evenly used
    assert even.components["setup:a"].value == pytest.approx(1.0)  # +1R each
    one = sm.s11_model_consistency(ctx([Spec(W, tag="a")] * 15))
    assert val(one) == 1.0
    none = sm.s11_model_consistency(ctx([Spec(W)] * 15))
    assert none.measured.status == "not_computable"
    assert "no repeatable model" in (none.measured.reason or "")


def test_s12_exposure_overlap() -> None:
    # 10 sequential trades of 1000, plus one opened during the first -> max concurrent 2000.
    specs = [Spec(W) for _ in range(10)]
    specs.append(Spec(W, at=T0 + timedelta(minutes=10), hold=5))
    r = sm.s12_exposure(ctx(specs, balance=1000.0))
    assert r.components["max_concurrent_notional"].value == pytest.approx(2000)
    assert val(r) == pytest.approx(2.0)
    assert r.components["median_leverage"].status == "not_computable"


def test_s13_sessions() -> None:
    # 10 trades opened 02:00 UTC (+2R) and 10 opened 18:00 UTC (-1R): range = 3R
    specs = [Spec(W, move=2.0, at=T0 + timedelta(days=d, hours=2)) for d in range(10)]
    specs += [Spec(L, at=T0 + timedelta(days=d, hours=18)) for d in range(10)]
    r = sm.s13_time_segmentation(ctx(specs))
    assert val(r) == pytest.approx(3.0)
    assert r.components["session:asia"].value == pytest.approx(2.0)
    assert r.components["session:new_york"].value == pytest.approx(-1.0)
    assert "multiple comparisons" in r.notes[0]


def test_s14_symbol_concentration() -> None:
    # BTC |pnl| 20 x 10 = 200, ETH 10 x 10 = 100 -> top share 2/3
    specs = [Spec(W, move=2.0, symbol="BTCUSDT"), Spec(L, symbol="ETHUSDT")] * 10
    r = sm.s14_symbol_concentration(ctx(specs))
    assert val(r) == pytest.approx(2 / 3)
    assert r.components["pnl_share:ETHUSDT"].value == pytest.approx(1 / 3)


def test_systematic_deterministic_and_synthetic_flag() -> None:
    s = generate_session(SynthConfig(n_trades=120, seed=4, with_tags=True))
    a = [r.model_dump() for r in sm.compute_systematic(build_context(s))]
    b = [r.model_dump() for r in sm.compute_systematic(build_context(s))]
    assert a == b
    assert all(r["measured"]["data_origin"] == "synthetic" for r in a)


def test_s04_weak_edge_reports_includes_zero() -> None:
    # +2R / -1R over 30 trades: mean 0.5, SE ~0.27 -> interval includes zero
    r = sm.s04_edge_confidence(ctx([Spec(W, move=2.0), Spec(L)] * 15))
    assert "includes zero" in r.notes[0]


def test_vectorized_max_run_matches_scalar() -> None:
    import numpy as np

    rng = np.random.default_rng(3)
    flags = rng.random((200, 40)) < 0.5
    expected = [sm._max_run(row.tolist()) for row in flags]
    assert sm._max_run_rows(flags).tolist() == expected
