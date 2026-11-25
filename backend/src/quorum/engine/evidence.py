"""Evidence: Wilson CI, seeded bootstrap, strength tiers, Measured builders.

METRICS.md §1. Strength uses n (eligible events) and w (CI width). For
proportions, differences of proportions and correlations, w is the absolute
CI width. For unbounded ratios (e.g. hold-time ratio), w is the CI width
relative to |value| (D-016), because absolute width has no common scale.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
import numpy.typing as npt

from quorum import rules
from quorum.schemas.measured import CI95, DataOrigin, Kind, Measured, Provenance, Strength

WidthMode = Literal["absolute", "relative"]
FloatArray = npt.NDArray[np.float64]


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float, float]:
    """Wilson score interval. Returns (p_hat, low, high)."""
    if n <= 0:
        raise ValueError("n must be positive")
    if not 0 <= k <= n:
        raise ValueError("k must be in [0, n]")
    p = k / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return p, max(0.0, centre - half), min(1.0, centre + half)


def bootstrap_ci(
    samples: Sequence[Sequence[float] | FloatArray],
    statistic: Callable[..., float],
    seed: int = rules.DEFAULT_SEED,
    b: int = rules.BOOTSTRAP_B,
    alpha: float = 0.05,
    vectorized: Callable[..., FloatArray] | None = None,
) -> tuple[float, float, FloatArray]:
    """Percentile bootstrap. Each sample is resampled independently with replacement.

    The resampling indices are drawn once per sample as a (b, n) matrix, so the
    replicates are identical whether `statistic` (called per replicate on 1-D
    arrays) or `vectorized` (called once on (b, n) arrays, returning shape (b,))
    is used. Returns (low, high, replicate_values); non-finite replicates are dropped.
    """
    arrays = [np.asarray(s, dtype=np.float64) for s in samples]
    if any(a.size == 0 for a in arrays):
        raise ValueError("bootstrap samples must be non-empty")
    rng = np.random.default_rng(seed)
    resampled = [a[rng.integers(0, a.size, (b, a.size))] for a in arrays]
    if vectorized is not None:
        with np.errstate(divide="ignore", invalid="ignore"):
            reps = np.asarray(vectorized(*resampled), dtype=np.float64)
    else:
        reps = np.asarray([statistic(*(r[i] for r in resampled)) for i in range(b)])
    finite = reps[np.isfinite(reps)]
    if finite.size == 0:
        raise ValueError("no finite bootstrap replicates")
    low, high = np.quantile(finite, [alpha / 2, 1 - alpha / 2])
    return float(low), float(high), finite


def strength(
    n: int,
    ci: tuple[float, float] | None,
    min_n: int,
    value: float | None = None,
    width_mode: WidthMode = "absolute",
) -> Strength:
    """Evidence tier (METRICS.md §1)."""
    if n < min_n:
        return "insufficient"
    if ci is None:
        return "weak"
    width = ci[1] - ci[0]
    if width_mode == "relative":
        if value is None or value == 0:
            return "weak"
        width = width / abs(value)
    width -= 1e-12  # float tolerance at tier boundaries
    if n >= rules.STRONG_MIN_N and width <= rules.STRONG_MAX_WIDTH:
        return "strong"
    if n >= rules.MODERATE_MIN_N and width <= rules.MODERATE_MAX_WIDTH:
        return "moderate"
    return "weak"


def needs_more(have: int, need: int, noun: str) -> str:
    missing = need - have
    return f"needs {missing} more {noun} (have {have}, need {need})"


@dataclass(frozen=True)
class MeasuredFactory:
    """Builds Measured objects bound to one session's data origin."""

    data_origin: DataOrigin
    rules_version: str = rules.RULES_VERSION

    def computed(
        self,
        value: float,
        unit: str,
        *,
        n_obs: int,
        min_n: int = 1,
        kind: Kind = "metric",
        provenance: Provenance = "engineering_rule",
        ci: tuple[float, float] | None = None,
        ci_method: Literal["wilson", "bootstrap"] = "bootstrap",
        seed: int | None = None,
        width_mode: WidthMode = "absolute",
        refs: Sequence[str] = (),
        forced_strength: Strength | None = None,
    ) -> Measured:
        tier = forced_strength or strength(n_obs, ci, min_n, value, width_mode)
        if tier == "insufficient":  # caller passed n below min: degrade honestly
            return self.missing(
                "insufficient_data",
                needs_more(n_obs, min_n, "observations"),
                unit,
                n_obs=n_obs,
                kind=kind,
                provenance=provenance,
            )
        ci95 = None
        if ci is not None:
            low, high = min(ci[0], value), max(ci[1], value)
            ci95 = CI95(low=low, high=high, method=ci_method, seed=seed)
        return Measured(
            value=float(value),
            unit=unit,
            kind=kind,
            provenance=provenance,
            status="computed",
            n_obs=n_obs,
            evidence_strength=tier,
            ci95=ci95,
            evidence_refs=list(refs),
            rules_version=self.rules_version,
            data_origin=self.data_origin,
        )

    def missing(
        self,
        status: Literal["insufficient_data", "not_computable"],
        reason: str,
        unit: str,
        *,
        n_obs: int = 0,
        kind: Kind = "metric",
        provenance: Provenance = "engineering_rule",
        refs: Sequence[str] = (),
    ) -> Measured:
        return Measured(
            value=None,
            unit=unit,
            kind=kind,
            provenance=provenance,
            status=status,
            reason=reason,
            n_obs=n_obs,
            evidence_strength="insufficient",
            evidence_refs=list(refs),
            rules_version=self.rules_version,
            data_origin=self.data_origin,
        )

    def observed(
        self,
        value: float,
        unit: str,
        *,
        n_obs: int,
        min_n: int = 1,
        kind: Kind = "observed_finding",
        refs: Sequence[str] = (),
    ) -> Measured:
        """An exact fact from the data: strength reflects only how many events it rests on."""
        tier = strength(n_obs, (value, value), min_n)
        if tier == "insufficient":
            return self.missing(
                "insufficient_data",
                needs_more(n_obs, min_n, "trades"),
                unit,
                n_obs=n_obs,
                kind=kind,
            )
        return self.computed(
            value,
            unit,
            n_obs=n_obs,
            min_n=min_n,
            kind=kind,
            provenance="observed_finding",
            forced_strength=tier,
            refs=refs,
        )

    def proportion(
        self,
        k: int,
        n: int,
        *,
        min_n: int,
        noun: str,
        unit: str = "share",
        kind: Kind = "metric",
        refs: Sequence[str] = (),
    ) -> Measured:
        """Share k/n with Wilson CI, or insufficient_data below min_n."""
        if n < max(min_n, 1):
            return self.missing(
                "insufficient_data", needs_more(n, max(min_n, 1), noun), unit, n_obs=n, kind=kind
            )
        p, low, high = wilson(k, n)
        return self.computed(
            p,
            unit,
            n_obs=n,
            min_n=min_n,
            kind=kind,
            ci=(low, high),
            ci_method="wilson",
            refs=refs,
        )
