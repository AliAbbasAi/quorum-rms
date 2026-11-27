"""The ensemble graph (PERSONAS.md §1): scenario layer -> personas in parallel -> meta agent,
orchestrated with LangGraph (CLAUDE.md stack). Each node keeps its own call log, so parallel
persona nodes never touch shared state."""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict

from quorum.ensemble.agents import run_persona
from quorum.ensemble.llm import LLMClient
from quorum.ensemble.meta import Meta, build_meta, pred
from quorum.ensemble.policy import MarketView
from quorum.ensemble.scenario import build_scenario
from quorum.ensemble.schemas import (
    VS1_PERSONAS,
    AgentOutput,
    CallRecord,
    EventSpec,
    Mode,
    PersonaSpec,
    PersonaState,
    Reaction,
    ReactionStatus,
    Scenario,
    load_persona,
)
from quorum.market.bars import Bars
from quorum.schemas.measured import Measured

RunStatus = Literal["complete", "partial", "failed"]


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class AgentOutputOut(_Out):
    action: str
    size_multiplier: Measured
    stop_atr_mult: Measured | None
    emotional_state: dict[str, Measured]
    active_biases: list[str]
    rationale: str
    evidence_refs: list[str]
    uncertainty: Measured
    llm_status: str
    rules_fired: list[str]
    override_flags: list[str]


class ReactionOut(_Out):
    agent_key: str
    display: str
    status: ReactionStatus
    attempts: int
    error: str | None
    permitted_actions: list[str]
    pi: dict[str, Measured]
    size_bounds: list[Measured]
    output: AgentOutputOut | None


class Provenance(_Out):
    llm_mode: Mode
    model_ids: list[str]
    prompt_hashes: list[str]
    persona_hashes: dict[str, str]
    calls: list[CallRecord]


class SimulationResult(_Out):
    status: RunStatus
    mode: Mode
    seed: int
    state: PersonaState
    scenario: Scenario
    reactions: list[ReactionOut]
    meta: Meta
    coverage: Measured  # n_ok / personas in the run
    provenance: Provenance


def _out(o: AgentOutput) -> AgentOutputOut:
    return AgentOutputOut(
        action=o.action,
        size_multiplier=pred(o.size_multiplier, "x size", 1),
        stop_atr_mult=pred(o.stop_atr_mult, "ATR", 1) if o.stop_atr_mult is not None else None,
        emotional_state={k: pred(v, "persona-model 0-1", 1) for k, v in o.emotional_state.items()},
        active_biases=o.active_biases,
        rationale=o.rationale,
        evidence_refs=o.evidence_refs,
        uncertainty=pred(o.uncertainty, "0-1", 1),
        llm_status=o.llm_status,
        rules_fired=o.rules_fired,
        override_flags=o.override_flags,
    )


def reaction_out(r: Reaction) -> ReactionOut:
    p = r.policy
    return ReactionOut(
        agent_key=r.agent_key,
        display=r.display,
        status=r.status,
        attempts=r.attempts,
        error=r.error,
        permitted_actions=list(p.permitted_actions) if p else [],
        pi={a: pred(v, "probability", 1) for a, v in p.pi.items()} if p else {},
        size_bounds=[pred(x, "x size", 1) for x in p.size_bounds] if p else [],
        output=_out(r.output) if r.output else None,
    )


class GraphState(TypedDict, total=False):
    scenario: Scenario
    view: MarketView
    reactions: Annotated[list[Reaction], operator.add]
    calls: Annotated[list[CallRecord], operator.add]
    meta: Meta


def build_graph(
    event: EventSpec,
    bars: Bars,
    state: PersonaState,
    personas: list[PersonaSpec],
    mode: Mode,
    seed: int,
    llm: LLMClient | None,
) -> Any:
    use_llm = llm if mode == "policy_bounded_llm" else None
    g: StateGraph[GraphState] = StateGraph(GraphState)

    def scenario_layer(_: GraphState) -> dict[str, Any]:
        calls: list[CallRecord] = []
        sc, mv = build_scenario(event, bars, use_llm, calls)
        return {"scenario": sc, "view": mv, "calls": calls}

    def persona_node(spec: PersonaSpec) -> Any:
        def node(s: GraphState) -> dict[str, Any]:
            calls: list[CallRecord] = []
            r = run_persona(spec, state, s["scenario"], s["view"], mode, seed, use_llm, calls)
            return {"reactions": [r], "calls": calls}

        return node

    def meta_agent(s: GraphState) -> dict[str, Any]:
        calls: list[CallRecord] = []
        order = {p.slug: i for i, p in enumerate(personas)}
        rs = sorted(s.get("reactions", []), key=lambda r: order[r.agent_key])
        return {"meta": build_meta(rs, s["scenario"], use_llm, calls), "calls": calls}

    g.add_node("scenario_layer", scenario_layer)  # type: ignore[call-overload]
    g.add_node("meta_agent", meta_agent)  # type: ignore[call-overload]
    g.add_edge(START, "scenario_layer")
    for p in personas:
        g.add_node(p.slug, persona_node(p))
        g.add_edge("scenario_layer", p.slug)
    g.add_edge([p.slug for p in personas], "meta_agent")
    g.add_edge("meta_agent", END)
    return g.compile()


def run_ensemble(
    event: EventSpec,
    bars: Bars,
    state: PersonaState,
    mode: Mode,
    seed: int,
    llm: LLMClient | None,
    slugs: tuple[str, ...] = VS1_PERSONAS,
) -> SimulationResult:
    if mode == "policy_bounded_llm" and llm is None:
        raise ValueError("policy_bounded_llm needs an LLM client")
    personas = [load_persona(s) for s in slugs]
    graph = build_graph(event, bars, state, personas, mode, seed, llm)
    final: GraphState = graph.invoke({"reactions": [], "calls": []})
    order = {p.slug: i for i, p in enumerate(personas)}
    reactions = sorted(final["reactions"], key=lambda r: order[r.agent_key])
    n_ok = sum(1 for r in reactions if r.status in ("ok", "policy_fallback"))
    status: RunStatus = "complete" if n_ok == len(personas) else "partial" if n_ok > 0 else "failed"
    calls = final["calls"]
    return SimulationResult(
        status=status,
        mode=mode,
        seed=seed,
        state=state,
        scenario=final["scenario"],
        reactions=[reaction_out(r) for r in reactions],
        meta=final["meta"],
        coverage=pred(n_ok / len(personas), "share of personas", len(personas)),
        provenance=Provenance(
            llm_mode=mode,
            model_ids=sorted({c.model_id for c in calls}),
            prompt_hashes=[c.prompt_hash for c in calls],
            persona_hashes={p.slug: p.file_hash for p in personas},
            calls=calls,
        ),
    )
