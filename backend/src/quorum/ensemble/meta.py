"""Meta agent (node 10, PERSONAS.md §6 without the comparator): deterministic aggregate, then a
narration that may only repeat its numbers."""

from __future__ import annotations

import math
import statistics
from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict

from quorum.engine.evidence import MeasuredFactory
from quorum.ensemble.guards import numeric_guard
from quorum.ensemble.llm import LLMClient, LLMError, run_call
from quorum.ensemble.scenario import fact_numbers
from quorum.ensemble.schemas import EMOTIONS, RISK_ON, CallRecord, Reaction, Scenario
from quorum.schemas.measured import Measured

BENCHMARK = "stable_professional"
OUTLIER_Z = 1.5
ALL_DISPLAYS = (
    "Revenge Trader",
    "Hopium Holder",
    "Stable Professional",
    "Hyper Scalper",
    "Momentum Chaser",
    "Hesitant Perfectionist",
    "Post-Drawdown Cautious",
    "Narrative Maxi",
)

_F = MeasuredFactory("synthetic")


def pred(value: float, unit: str, n: int) -> Measured:
    """A persona-model number: never a measurement of the user (D-036)."""
    if n <= 0:
        return _F.missing(
            "insufficient_data",
            "no persona produced an answer",
            unit,
            kind="model_prediction",
        )
    return _F.computed(
        round(float(value), 4),
        unit,
        n_obs=n,
        kind="model_prediction",
        provenance="engineering_rule",
        forced_strength="weak",
    )


class Aggregate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    n_ok: int
    mode_action: str | None
    action_share: dict[str, Measured]
    size_mean: Measured
    size_median: Measured
    size_iqr: Measured
    emotion_mean: dict[str, Measured]
    emotion_sd: dict[str, Measured]
    disagreement: Measured  # normalised Shannon entropy of actions: 0 all agree, 1 all differ
    polarization: Measured  # share of personas choosing a risk-on action
    outliers: list[str]
    consensus: list[str]
    disagreements: list[str]
    divergence: list[str]  # personas whose action differs from the benchmark persona


class Meta(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    aggregate: Aggregate
    summary_text: str
    summary_source: Literal["llm", "template"]


def aggregate(reactions: list[Reaction]) -> Aggregate:
    done = [r for r in reactions if r.output is not None]
    n = len(done)
    actions = [r.output.action for r in done if r.output]
    counts = Counter(actions)
    mode = counts.most_common(1)[0][0] if counts else None
    sizes = [r.output.size_multiplier for r in done if r.output]
    q = statistics.quantiles(sizes, n=4, method="inclusive") if n >= 2 else [0.0, 0.0, 0.0]
    if n >= 2 and len(counts) > 1:
        h = -sum((c / n) * math.log(c / n) for c in counts.values())
        dis = h / math.log(n)
    else:
        dis = 0.0
    emo_mean: dict[str, Measured] = {}
    emo_sd: dict[str, Measured] = {}
    zs: dict[str, float] = {r.agent_key: 0.0 for r in done}
    for k in EMOTIONS:
        xs = [r.output.emotional_state[k] for r in done if r.output]
        mu = statistics.fmean(xs) if xs else 0.0
        sd = statistics.stdev(xs) if n >= 2 else 0.0
        emo_mean[k] = pred(mu, "persona-model 0-1", n)
        emo_sd[k] = pred(sd, "persona-model 0-1", n)
        if sd > 0:
            for r in done:
                assert r.output is not None
                zs[r.agent_key] = max(zs[r.agent_key], abs(r.output.emotional_state[k] - mu) / sd)
    outliers = [
        r.display
        for r in done
        if r.output and r.output.action != mode and zs[r.agent_key] > OUTLIER_Z
    ]
    bench = next((r for r in done if r.agent_key == BENCHMARK), None)
    divergence = [
        f"{r.display}: {r.output.action} vs benchmark {bench.output.action}"
        for r in done
        if bench
        and bench.output
        and r.output
        and r is not bench
        and r.output.action != bench.output.action
    ]
    return Aggregate(
        n_ok=n,
        mode_action=mode,
        action_share={a: pred(c / n, "share", n) for a, c in sorted(counts.items())},
        size_mean=pred(statistics.fmean(sizes) if sizes else 0.0, "x size", n),
        size_median=pred(statistics.median(sizes) if sizes else 0.0, "x size", n),
        size_iqr=pred(q[2] - q[0], "x size", n),
        emotion_mean=emo_mean,
        emotion_sd=emo_sd,
        disagreement=pred(dis, "entropy 0-1", n),
        polarization=pred(sum(1 for a in actions if a in RISK_ON) / n if n else 0.0, "share", n),
        outliers=outliers,
        consensus=[f"{c} of {n} chose {a}" for a, c in counts.most_common() if c >= 2],
        disagreements=[
            f"{r.display} chose {r.output.action}"
            for r in done
            if r.output and r.output.action != mode
        ],
        divergence=divergence,
    )


def _v(m: Measured) -> float:
    return m.value if m.value is not None else 0.0


def template_summary(agg: Aggregate, n_total: int) -> str:
    if agg.n_ok == 0:
        return f"No persona produced an answer (0 of {n_total})."
    parts = [f"{agg.n_ok} of {n_total} personas answered."]
    if agg.consensus:
        parts.append("Most common: " + "; ".join(agg.consensus) + ".")
    else:
        parts.append("Every persona chose a different action.")
    parts.append(
        f"Risk-on share {_v(agg.polarization):.2f}, disagreement {_v(agg.disagreement):.2f}, "
        f"mean size x{_v(agg.size_mean):.2f}."
    )
    if agg.divergence:
        parts.append("Different from the benchmark: " + "; ".join(agg.divergence) + ".")
    return " ".join(parts)


NARRATION_SYSTEM = (
    "You summarise how hypothesized trading personas reacted to one market moment, for a "
    "research study. Use only the numbers and names given. Emotions are variables of the persona "
    "model, not of any real person. No advice, no forecasts, at most 100 words, plain prose."
)


def narrate(
    agg: Aggregate,
    reactions: list[Reaction],
    sc: Scenario,
    llm: LLMClient | None,
    calls: list[CallRecord],
) -> tuple[str, Literal["llm", "template"]]:
    template = template_summary(agg, len(reactions))
    if llm is None or agg.n_ok == 0:
        return template, "template"
    lines = [
        f"- {r.display}: {r.output.action}, size x{r.output.size_multiplier:g}"
        for r in reactions
        if r.output
    ]
    prompt = (
        f"Event: {sc.label} ({sc.symbol}). Brief: {sc.brief_text}\nReactions:\n"
        + "\n".join(lines)
        + f"\nAggregate: {template}"
    )
    allowed = [*fact_numbers(sc.facts), float(agg.n_ok), float(len(reactions)), 1.0, 4.0, 24.0]
    allowed += [
        _v(m)
        for m in (agg.size_mean, agg.size_median, agg.size_iqr, agg.disagreement, agg.polarization)
    ]
    allowed += [_v(m) for m in agg.action_share.values()]
    allowed += [r.output.size_multiplier for r in reactions if r.output]
    allowed += [float(c) for c in range(len(reactions) + 1)]
    present = {r.display for r in reactions}
    for _ in range(2):
        try:
            text = run_call(llm, "meta_agent", NARRATION_SYSTEM, prompt, None, 20.0, calls)
        except LLMError:
            return template, "template"
        foreign = [d for d in ALL_DISPLAYS if d not in present and d.lower() in text.lower()]
        if (
            text.strip()
            and numeric_guard(text, allowed)
            and not foreign
            and len(text.split()) <= 120
        ):
            return text.strip(), "llm"
        calls[-1] = calls[-1].model_copy(update={"status": "rejected"})
    return template, "template"


def build_meta(
    reactions: list[Reaction], sc: Scenario, llm: LLMClient | None, calls: list[CallRecord]
) -> Meta:
    agg = aggregate(reactions)
    text, source = narrate(agg, reactions, sc, llm, calls)
    return Meta(aggregate=agg, summary_text=text, summary_source=source)
