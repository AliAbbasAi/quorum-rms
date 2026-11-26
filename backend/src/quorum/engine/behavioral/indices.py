"""Behavioral indices (METRICS.md §3).

Each index is the mean of its inputs after a piecewise-linear map (anchor a
-> 0, anchor b -> 1, clipped). Only inputs that are `computed` (hence at
least Weak evidence) are used. `coverage` = used inputs / defined inputs.
Index evidence strength is the weakest strength among the inputs used.
"""

from __future__ import annotations

from quorum import rules
from quorum.engine.context import Context
from quorum.schemas.measured import Measured, Strength
from quorum.schemas.report import MetricResult

_STRENGTH_ORDER: dict[Strength, int] = {"insufficient": 0, "weak": 1, "moderate": 2, "strong": 3}

# Inputs whose journal variant is on a different scale from the anchors (defined for sim data).
_SIM_ONLY_SCALE = {"F15": "anchors are defined for the simulator variant (share), not minutes"}


def scale(value: float, a: float, b: float) -> float:
    """Piecewise-linear map a -> 0, b -> 1, clipped to [0, 1]. Works for a > b."""
    t = (value - a) / (b - a)
    return min(1.0, max(0.0, t))


def _input_measured(key: str, features: dict[str, MetricResult]) -> tuple[Measured | None, str]:
    """Resolve an index input key to (measured, why-unavailable)."""
    base, _, sub = key.partition(".")
    if base.startswith("sim") or base not in features:
        return None, "not measurable from a trade journal (simulator or market data needed)"
    if base in _SIM_ONLY_SCALE and features[base].measured.unit != "share":
        return None, _SIM_ONLY_SCALE[base]
    res = features[base]
    if sub and sub != "negative":
        m = res.components.get(sub)
        if m is None:
            return None, f"{key} not available"
        return m, "" if m.status == "computed" else (m.reason or m.status)
    m = res.measured
    return m, "" if m.status == "computed" else (m.reason or m.status)


def compute_indices(ctx: Context, features: list[MetricResult]) -> list[MetricResult]:
    by_id = {f.id: f for f in features}
    out: list[MetricResult] = []
    for index_id, inputs in rules.INDEX_INPUTS.items():
        label = rules.INDEX_LABELS[index_id]
        scores: dict[str, Measured] = {}
        used: list[Measured] = []
        notes: list[str] = []
        for key, (a, b) in inputs.items():
            m, why = _input_measured(key, by_id)
            if m is None or m.status != "computed" or m.value is None:
                notes.append(f"{key}: {why}")
                continue
            raw = max(0.0, -m.value) if key.endswith(".negative") else m.value
            s = scale(raw, a, b)
            used.append(m)
            scores[key] = ctx.factory.computed(
                s,
                "score 0-1",
                kind="score",
                n_obs=m.n_obs,
                forced_strength=m.evidence_strength,
                refs=m.evidence_refs,
            )
        coverage = len(used) / len(inputs)
        if not used:
            measured = ctx.factory.missing(
                "not_computable",
                "none of this index's inputs can be measured from this data",
                "index 0-1",
                kind="index",
            )
        else:
            weakest = min((m.evidence_strength for m in used), key=_STRENGTH_ORDER.__getitem__)
            measured = ctx.factory.computed(
                sum(s.value or 0.0 for s in scores.values()) / len(scores),
                "index 0-1",
                kind="index",
                n_obs=min(m.n_obs for m in used),
                forced_strength=weakest,
            )
        comps = dict(scores)
        comps["coverage"] = (
            ctx.factory.computed(
                coverage, "share of inputs", n_obs=len(inputs), forced_strength="strong"
            )
            if used
            else ctx.factory.missing("not_computable", "no inputs measurable", "share")
        )
        out.append(
            MetricResult(
                id=index_id,
                label=label,
                lens="index",
                measured=measured,
                components=comps,
                notes=notes,
            )
        )
    return out
