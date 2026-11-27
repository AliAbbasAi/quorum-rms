"""Guards on LLM output (PERSONAS.md §4, ARCHITECTURE §4): the model may choose and word things,
never originate a number."""

from __future__ import annotations

import json
import re
from typing import Any

from quorum.ensemble.schemas import EMOTIONS, AgentOutput, PersonaSpec, PolicyOutput

EMOTION_SHIFT = 0.15
_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?Z?)?\b|\b\d{1,2}:\d{2}\b")
_NUM_RE = re.compile(r"(?<![A-Za-z_])[-+−]?\d+(?:\.\d+)?")


def _numbers(text: str) -> list[str]:
    text = _DATE_RE.sub(" ", text)
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # 20,412.5 -> 20412.5
    return [m.replace("−", "-") for m in _NUM_RE.findall(text)]


def _matches(token: str, value: float) -> bool:
    num = abs(float(token))
    decimals = len(token.split(".")[1]) if "." in token else 0
    v = abs(value)
    return abs(num - round(v, decimals)) < 1e-9 or abs(num - v) <= 0.5 * 10**-decimals + 1e-9


def numeric_guard(text: str, allowed: list[float]) -> bool:
    """True when every number in `text` is one of `allowed`, as given or rounded."""
    return all(any(_matches(t, v) for v in allowed) for t in _numbers(text))


def bad_numbers(text: str, allowed: list[float]) -> list[str]:
    return [t for t in _numbers(text) if not any(_matches(t, v) for v in allowed)]


def check_agent(
    raw: str,
    spec: PersonaSpec,
    policy: PolicyOutput,
    fact_ids: set[str],
    allowed_numbers: list[float],
) -> tuple[AgentOutput | None, list[str]]:
    """Validate one persona answer. Returns (output, []) or (None, reasons)."""
    errors: list[str] = []
    try:
        data: Any = json.loads(raw)
    except json.JSONDecodeError:
        return None, ["answer is not JSON"]
    if not isinstance(data, dict):
        return None, ["answer is not a JSON object"]
    action = data.get("action")
    if action not in policy.permitted_actions:
        errors.append(f"action {action!r} not permitted")
    size = data.get("size_multiplier")
    lo, hi = policy.size_bounds
    if not isinstance(size, int | float) or not (lo - 1e-9 <= float(size) <= hi + 1e-9):
        errors.append(f"size {size!r} outside [{lo}, {hi}]")
    emo = data.get("emotional_state")
    if not isinstance(emo, dict) or set(emo) != set(EMOTIONS):
        errors.append("emotional_state must have exactly " + ", ".join(EMOTIONS))
        emo = {}
    for k in EMOTIONS:
        x = emo.get(k) if isinstance(emo, dict) else None
        base = policy.baseline_emotions[k]
        if x is not None and (
            not isinstance(x, int | float)
            or abs(float(x) - base) > EMOTION_SHIFT + 1e-9
            or not 0 <= float(x) <= 1
        ):
            errors.append(f"{k} {x!r} more than {EMOTION_SHIFT} from baseline {base}")
    biases = data.get("active_biases")
    if not isinstance(biases, list) or any(b not in spec.bias_whitelist for b in biases):
        errors.append("biases must come from the whitelist")
    refs = data.get("evidence_refs")
    if not isinstance(refs, list) or not refs or any(r not in fact_ids for r in refs):
        errors.append("evidence_refs must be existing fact ids")
    rationale = data.get("rationale")
    if not isinstance(rationale, str) or not rationale.strip():
        errors.append("rationale missing")
    else:
        bad = bad_numbers(rationale, allowed_numbers)
        if bad:
            errors.append("rationale has numbers not in the facts: " + ", ".join(bad[:5]))
    unc = data.get("uncertainty")
    if not isinstance(unc, int | float) or not 0 <= float(unc) <= 1:
        errors.append("uncertainty must be in [0, 1]")
    if errors:
        return None, errors
    return (
        AgentOutput(
            action=action,
            size_multiplier=round(float(size), 4),  # type: ignore[arg-type]
            stop_atr_mult=policy.stop_atr_mult,
            emotional_state={k: round(float(emo[k]), 3) for k in EMOTIONS},
            active_biases=list(biases),  # type: ignore[arg-type]
            rationale=rationale.strip(),  # type: ignore[union-attr]
            evidence_refs=list(refs),  # type: ignore[arg-type]
            uncertainty=round(float(unc), 3),  # type: ignore[arg-type]
            llm_status="ok",
            rules_fired=policy.rules_fired,
            override_flags=[],
        ),
        [],
    )
