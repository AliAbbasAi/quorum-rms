from __future__ import annotations

import numpy as np
import pytest

from quorum.engine.evidence import MeasuredFactory, bootstrap_ci, needs_more, strength, wilson


def test_wilson_hand_computed() -> None:
    # k=8, n=10: textbook Wilson 95% = (0.4902, 0.9433)
    p, low, high = wilson(8, 10)
    assert p == 0.8
    assert low == pytest.approx(0.4902, abs=1e-4)
    assert high == pytest.approx(0.9433, abs=1e-4)


def test_wilson_edges_stay_in_unit_interval() -> None:
    assert wilson(0, 5)[1] == 0.0
    assert wilson(5, 5)[2] == 1.0
    with pytest.raises(ValueError):
        wilson(1, 0)
    with pytest.raises(ValueError):
        wilson(6, 5)


def test_bootstrap_is_seeded_and_brackets_mean() -> None:
    data = np.arange(1.0, 101.0)
    a = bootstrap_ci([data], lambda x: float(np.mean(x)), seed=7, b=500)
    b = bootstrap_ci([data], lambda x: float(np.mean(x)), seed=7, b=500)
    assert a[0] == b[0] and a[1] == b[1]
    assert a[0] < 50.5 < a[1]
    c = bootstrap_ci([data], lambda x: float(np.mean(x)), seed=8, b=500)
    assert (a[0], a[1]) != (c[0], c[1])


def test_bootstrap_two_sample_difference() -> None:
    hi = np.ones(50)
    lo = np.zeros(50)
    low, high, _ = bootstrap_ci([hi, lo], lambda a, b: float(a.mean() - b.mean()), b=200)
    assert low == high == 1.0


@pytest.mark.parametrize(
    ("n", "ci", "min_n", "expected"),
    [
        (5, (0.1, 0.2), 8, "insufficient"),
        (8, None, 8, "weak"),
        (40, (0.3, 0.6), 8, "strong"),  # w = 0.30
        (40, (0.3, 0.61), 8, "moderate"),
        (20, (0.1, 0.55), 8, "moderate"),  # w = 0.45
        (19, (0.1, 0.2), 8, "weak"),
        (25, (0.0, 0.9), 8, "weak"),
    ],
)
def test_strength_tiers(n: int, ci: tuple[float, float] | None, min_n: int, expected: str) -> None:
    assert strength(n, ci, min_n) == expected


def test_strength_relative_width() -> None:
    # value 2.0, CI width 0.5 -> relative 0.25 -> strong at n=40
    assert strength(40, (1.8, 2.3), 10, value=2.0, width_mode="relative") == "strong"


def test_factory_proportion_and_insufficient() -> None:
    f = MeasuredFactory("synthetic")
    m = f.proportion(3, 5, min_n=8, noun="losses")
    assert m.status == "insufficient_data" and m.value is None
    assert m.reason == needs_more(5, 8, "losses") == "needs 3 more losses (have 5, need 8)"
    ok = f.proportion(8, 10, min_n=8, noun="losses")
    assert ok.value == 0.8 and ok.ci95 is not None and ok.ci95.method == "wilson"
    assert ok.data_origin == "synthetic"


def test_factory_computed_degrades_below_min_n() -> None:
    f = MeasuredFactory("real")
    m = f.computed(1.0, "ratio", n_obs=2, min_n=10)
    assert m.status == "insufficient_data"


def test_vectorized_bootstrap_matches_loop() -> None:
    rng = np.random.default_rng(0)
    a, b = rng.normal(size=37), rng.normal(size=23)
    loop = bootstrap_ci([a, b], lambda x, y: float(x.mean() - np.median(y)), b=300)
    vec = bootstrap_ci(
        [a, b], lambda x, y: 0.0, b=300, vectorized=lambda x, y: x.mean(1) - np.median(y, 1)
    )
    np.testing.assert_allclose(loop[2], vec[2])
    assert (loop[0], loop[1]) == pytest.approx((vec[0], vec[1]))
