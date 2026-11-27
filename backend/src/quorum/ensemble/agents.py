"""Persona nodes (2-9): deterministic policy core, then an optional bounded LLM choice
(PERSONAS.md §4, ENSEMBLE_SPEC §6)."""

from __future__ import annotations

import json
import time
from typing import Any

from quorum.ensemble.guards import check_agent
from quorum.ensemble.llm import LLMClient, LLMError, run_call
from quorum.ensemble.policy import MarketView, compute_policy, policy_size, sample_action
from quorum.ensemble.scenario import fact_line, fact_numbers
from quorum.ensemble.schemas import (
    EMOTIONS,
    Action,
    AgentOutput,
    CallRecord,
    LlmStatus,
    Mode,
    PersonaSpec,
    PersonaState,
    PolicyOutput,
    Reaction,
    Scenario,
)

AGENT_TIMEOUT_S = 20.0  # PRD: per-agent timeout
MAX_ATTEMPTS = 2  # one retry after a rejected answer
FACTS_USED = ("setup_quality", "trend", "ret_4h", "ret_24h", "vol_regime")

SYSTEM = (
    "You play one hypothesized trading-behaviour persona in a research study. A deterministic "
    "policy has already decided which actions this persona may take and how likely each is. "
    "Choose one permitted action, a size inside the bounds, and adjust each emotion by at most "
    "0.15 from its baseline (emotions are variables of the persona model, not of any real "
    "person). Pick biases only from the whitelist and cite fact ids as evidence. In the "
    "rationale, write no number that is not given in the input. Answer with the JSON object only."
)


def _schema(spec: PersonaSpec, policy: PolicyOutput, fact_ids: list[str]) -> dict[str, Any]:
    biases: dict[str, Any] = {"type": "array", "items": {"type": "string"}}
    if spec.bias_whitelist:
        biases["items"] = {"type": "string", "enum": spec.bias_whitelist}
    return {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": list(policy.permitted_actions)},
            "size_multiplier": {"type": "number"},
            "emotional_state": {
                "type": "object",
                "properties": {k: {"type": "number"} for k in EMOTIONS},
                "required": list(EMOTIONS),
                "additionalProperties": False,
            },
            "active_biases": biases,
            "rationale": {"type": "string"},
            "evidence_refs": {"type": "array", "items": {"type": "string", "enum": fact_ids}},
            "uncertainty": {"type": "number"},
        },
        "required": [
            "action",
            "size_multiplier",
            "emotional_state",
            "active_biases",
            "rationale",
            "evidence_refs",
            "uncertainty",
        ],
        "additionalProperties": False,
    }


def _prompt(spec: PersonaSpec, st: PersonaState, sc: Scenario, policy: PolicyOutput) -> str:
    rules = "\n".join(f"- {r.id}: when {r.applies_when}: {r.effect}" for r in spec.decision_rules)
    facts = "\n".join(fact_line(f) for f in sc.facts)
    pi = ", ".join(f"{a} {p:.2f}" for a, p in sorted(policy.pi.items(), key=lambda x: -x[1]))
    emo = ", ".join(f"{k} {v:.3f}" for k, v in policy.baseline_emotions.items())
    return (
        f"Persona: {spec.display} ({spec.pattern}).\nRules:\n{rules}\n\n"
        f"Market: {sc.label}, {sc.symbol}, as of {sc.as_of}.\nFacts:\n{facts}\n\n"
        f"Persona state: {st.label}.\n"
        f"Policy probabilities: {pi}.\nPermitted actions: {', '.join(policy.permitted_actions)}.\n"
        f"Size multiplier bounds: {policy.size_bounds[0]} to {policy.size_bounds[1]}.\n"
        f"Baseline emotions: {emo}.\nBias whitelist: {', '.join(spec.bias_whitelist) or 'none'}."
    )


def allowed_numbers(sc: Scenario, st: PersonaState, policy: PolicyOutput) -> list[float]:
    nums = [*fact_numbers(sc.facts), 1.0, 4.0, 24.0, 15.0, 14.0, 50.0]
    nums += [round(v, 2) for v in policy.pi.values()] + list(policy.size_bounds)
    nums += list(policy.baseline_emotions.values())
    if st.r_open is not None:
        nums.append(st.r_open)
    nums += [float(st.losses_in_row), float(st.steps_since_last), 0.15]
    if policy.stop_atr_mult is not None:
        nums.append(policy.stop_atr_mult)
    return nums


def _policy_rationale(spec: PersonaSpec, policy: PolicyOutput, action: Action) -> str:
    n = len(policy.rules_fired)
    fired = (("rule " if n == 1 else "rules ") + ", ".join(policy.rules_fired)) if n else "no rule"
    return (
        f"{spec.display}: {fired} applied; the policy gave {action} a probability of "
        f"{policy.pi[action]:.2f}."
    )


def policy_output(
    spec: PersonaSpec,
    policy: PolicyOutput,
    action: Action,
    flags: list[str],
    llm_status: LlmStatus,
) -> AgentOutput:
    return AgentOutput(
        action=action,
        size_multiplier=policy_size(policy),
        stop_atr_mult=policy.stop_atr_mult,
        emotional_state=dict(policy.baseline_emotions),
        active_biases=[],
        rationale=_policy_rationale(spec, policy, action),
        evidence_refs=list(FACTS_USED),
        uncertainty=round(1.0 - max(policy.pi.values()), 3),
        llm_status=llm_status,
        rules_fired=list(policy.rules_fired),
        override_flags=flags,
    )


def run_persona(
    spec: PersonaSpec,
    st: PersonaState,
    sc: Scenario,
    mv: MarketView,
    mode: Mode,
    seed: int,
    llm: LLMClient | None,
    calls: list[CallRecord],
    timeout_s: float = AGENT_TIMEOUT_S,
) -> Reaction:
    base = {"agent_key": spec.slug, "display": spec.display}
    try:
        policy = compute_policy(spec, st, mv)
    except Exception as e:  # a broken persona fails alone (PERSONAS.md §1)
        return Reaction(**base, status="failed", attempts=0, error=str(e))
    if mode == "policy_only" or llm is None:
        action = sample_action(policy, seed, spec.slug)
        chosen = policy_output(spec, policy, action, [], "not_used")
        return Reaction(**base, status="ok", attempts=0, policy=policy, output=chosen)

    fact_ids = [f.id for f in sc.facts]
    schema = _schema(spec, policy, fact_ids)
    prompt = _prompt(spec, st, sc, policy)
    allowed = allowed_numbers(sc, st, policy)
    deadline = time.perf_counter() + timeout_s
    reasons: list[str] = []
    attempts = 0
    for _ in range(MAX_ATTEMPTS):
        left = deadline - time.perf_counter()
        if left <= 0:
            break
        attempts += 1
        text = (
            prompt
            if not reasons
            else prompt + "\n\nYour last answer was rejected: " + "; ".join(reasons)
        )
        try:
            raw = run_call(llm, spec.slug, SYSTEM, text, schema, left, calls)
        except LLMError as e:
            status = "timeout" if e.status == "timeout" else "failed"
            return Reaction(**base, status=status, attempts=attempts, error=str(e), policy=policy)
        out, reasons = check_agent(raw, spec, policy, set(fact_ids), allowed)
        if out is not None:
            return Reaction(**base, status="ok", attempts=attempts, policy=policy, output=out)
        calls[-1] = calls[-1].model_copy(update={"status": "rejected"})
    top = max(policy.permitted_actions, key=lambda a: policy.pi[a])
    fallback = policy_output(spec, policy, top, ["policy_fallback"], "rejected")
    return Reaction(
        **base,
        status="policy_fallback",
        attempts=attempts,
        error="; ".join(reasons) or "no time left",
        policy=policy,
        output=fallback,
    )


def dumps(r: Reaction) -> str:
    return json.dumps(r.model_dump(mode="json"), sort_keys=True)
