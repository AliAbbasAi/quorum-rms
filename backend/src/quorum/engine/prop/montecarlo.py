"""Pass probability by bootstrap (PROP_RULES.md §5).

With timestamps: block bootstrap by trading day (keeps intraday clustering);
each path has as many days as the history. Without timestamps: single trades
are resampled; each path has as many trades as the history (D-020). Every path
is replayed with the same core as the exact evaluation.
kind = model_prediction; assumption: days (or trades) are i.i.d.
"""

from __future__ import annotations

import statistics
from collections import Counter

import numpy as np

from quorum import rules
from quorum.engine.evidence import MeasuredFactory, strength
from quorum.engine.prop.core import replay
from quorum.engine.prop.timeline import Timeline
from quorum.schemas.measured import Measured
from quorum.schemas.prop import PassProbability, RuleSet


def pass_probability(
    rs: RuleSet,
    tl: Timeline,
    factory: MeasuredFactory,
    seed: int = rules.DEFAULT_SEED,
    paths: int = rules.PROP_MC_PATHS,
) -> PassProbability | None:
    n = len(tl.amounts)
    if n < rules.PROP_MIN_TRADES:
        return None
    rng = np.random.default_rng(seed)
    scaled = tl.sizing == "return_scaled"
    risk, lev, wk = tl.risk_pct, tl.leverage, tl.weekend

    if tl.days is not None:
        blocks: dict[int, list[int]] = {}
        for k, d in enumerate(tl.days):
            blocks.setdefault(d, []).append(k)
        day_blocks = list(blocks.values())
        n_units, unit = len(day_blocks), "trading days"
        picks = rng.integers(0, n_units, size=(paths, n_units))
    else:
        day_blocks = [[k] for k in range(n)]
        n_units, unit = n, "trades"
        picks = rng.integers(0, n, size=(paths, n))

    statuses: Counter[str] = Counter()
    fail_rules: Counter[str] = Counter()
    resolved_units: list[int] = []
    for row in picks:
        idx: list[int] = []
        days: list[int] | None = [] if tl.days is not None else None
        for pos, b in enumerate(row):
            block = day_blocks[b]
            idx.extend(block)
            if days is not None:
                days.extend([pos] * len(block))
        out = replay(
            rs,
            [tl.amounts[k] for k in idx],
            scaled,
            days=days,
            risk_pct=[risk[k] for k in idx],
            leverage=[lev[k] for k in idx],
            weekend=[wk[k] for k in idx] if wk is not None else None,
        )
        statuses[out.status] += 1
        if out.rule:
            fail_rules[out.rule] += 1
        if out.status != "incomplete":
            resolved_units.append(out.units_used)

    tier = strength(n_units, None, rules.PROP_MIN_TRADES if unit == "trades" else 5)
    has_target = rs.phases[-1].profit_target_pct is not None

    def prob(count: int) -> Measured:
        if tier == "insufficient":
            return factory.missing(
                "insufficient_data",
                f"needs more history ({n_units} {unit})",
                "probability",
                kind="model_prediction",
            )
        return factory.computed(
            count / paths,
            "probability",
            kind="model_prediction",
            n_obs=n_units,
            seed=seed,
            forced_strength=tier,
        )

    p_pass = (
        prob(statuses["passed"])
        if has_target
        else factory.missing(
            "not_computable",
            "this rule set has no profit target, so it cannot be passed",
            "probability",
            kind="model_prediction",
        )
    )
    if resolved_units:
        median = factory.computed(
            float(statistics.median(resolved_units)),
            unit,
            kind="model_prediction",
            n_obs=n_units,
            seed=seed,
            forced_strength=tier if tier != "insufficient" else "weak",
        )
    else:
        median = factory.missing(
            "not_computable",
            "no simulated path reached a pass or a breach",
            unit,
            kind="model_prediction",
        )
    block_txt = "trading days (block bootstrap)" if unit == "trading days" else "single trades"
    method = (
        f"{paths:,} seeded paths; each resamples {n_units} {block_txt} from your history "
        f"with replacement and replays them under the rule set. Assumes {unit} are "
        f"independent and identically distributed."
    )
    return PassProbability(
        p_pass=p_pass,
        p_incomplete=prob(statuses["incomplete"]),
        p_fail_by_rule={r: prob(c) for r, c in sorted(fail_rules.items())},
        median_units_to_resolution=median,
        method=method,
    )
