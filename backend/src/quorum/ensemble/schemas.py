"""Persona ensemble contracts (PERSONAS.md §5, ENSEMBLE_SPEC.md)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from quorum.schemas.measured import Measured

Action = Literal[
    "ENTER_LONG", "ENTER_SHORT", "STAND_ASIDE", "HOLD", "ADD", "EXIT", "MOVE_STOP_AWAY"
]
FLAT_ACTIONS: tuple[Action, ...] = ("ENTER_LONG", "ENTER_SHORT", "STAND_ASIDE")
POSITION_ACTIONS: tuple[Action, ...] = ("HOLD", "ADD", "EXIT", "MOVE_STOP_AWAY")
RISK_ON: frozenset[str] = frozenset({"ENTER_LONG", "ENTER_SHORT", "ADD", "MOVE_STOP_AWAY"})
EMOTIONS: tuple[str, ...] = ("fear", "greed", "stress", "confidence", "regret", "hope")
StateKind = Literal[
    "flat",
    "flat_after_loss",
    "flat_after_losses",
    "flat_in_drawdown",
    "long_underwater",
    "long_in_profit",
]
Mode = Literal["policy_only", "policy_bounded_llm"]
ReactionStatus = Literal["ok", "policy_fallback", "failed", "timeout", "invalid"]
LlmStatus = Literal["ok", "rejected", "not_used"]

PERSONA_DIR = Path(__file__).parent / "personas"
EVENT_DIR = Path(__file__).parent / "events"
VS1_PERSONAS: tuple[str, ...] = ("revenge_trader", "stable_professional", "hopium_holder")
ALL_PERSONAS: tuple[str, ...] = (
    *VS1_PERSONAS,
    "hyper_scalper",
    "momentum_chaser",
    "hesitant_perfectionist",
    "post_drawdown_cautious",
    "narrative_maxi",
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


# ---------- persona files ----------


class Params(_Strict):
    """PERSONAS.md §3 parameter vector (`lam` = λ, `l` = ℓ)."""

    lam: float
    m_L: float  # noqa: N815 - names follow PERSONAS.md
    m_W: float  # noqa: N815
    u: float
    s: float
    c: float
    h: float
    l: float  # noqa: E741
    w: float
    d: float
    a: float
    r: float
    k: float
    q: float


class Rule(_Strict):
    id: str
    applies_when: str
    effect: str
    refs: list[str]


class Ref(_Strict):
    id: str
    cite: str
    verified: bool


class Bounds(_Strict):
    min: float = Field(gt=0)
    max: float = Field(gt=0)


class PersonaSpec(_Strict):
    slug: str
    version: int
    display: str
    pattern: str
    parameters: Params
    decision_rules: list[Rule]
    forbidden_actions: list[Action]
    size_bounds: Bounds
    bias_whitelist: list[str]
    literature_refs: list[Ref]
    prompt_template_id: str
    known_limitations: list[str]
    file_hash: str = ""


def load_persona(slug: str) -> PersonaSpec:
    path = PERSONA_DIR / f"{slug}.yaml"
    raw = path.read_bytes()
    spec = PersonaSpec.model_validate(yaml.safe_load(raw.decode("utf-8")))
    if spec.slug != slug:
        raise ValueError(f"{path.name}: slug {spec.slug!r} does not match the file name")
    return spec.model_copy(update={"file_hash": hashlib.sha256(raw).hexdigest()[:16]})


# ---------- events and scenario ----------


class EventSpec(_Strict):
    id: str
    label: str
    symbol: str
    interval: str
    as_of: str  # ISO UTC
    window_days: int
    note: str = ""


def list_events() -> list[EventSpec]:
    events = [
        EventSpec.model_validate(yaml.safe_load(p.read_text(encoding="utf-8")))
        for p in EVENT_DIR.glob("*.yaml")
    ]
    return sorted(events, key=lambda e: (e.as_of, e.id))


class Fact(_Strict):
    id: str
    label: str
    value: Measured | None = None  # numbers
    text: str | None = None  # categories (trend, volatility regime)


class Scenario(_Strict):
    event_id: str
    label: str
    symbol: str
    as_of: str
    facts: list[Fact]
    brief_text: str
    brief_source: Literal["llm", "template"]
    snapshot_hash: str


class PersonaState(_Strict):
    kind: StateKind
    label: str
    position: Literal["flat", "long", "short"]
    r_open: float | None  # open P&L in R (None when flat)
    deepening: bool
    last_trade_dir: Literal["long", "short"] | None
    last_outcome: Literal["win", "loss"] | None
    steps_since_last: int
    losses_in_row: int
    drawdown_pct: float = 0.0  # account below its peak, %


STATES: dict[str, PersonaState] = {
    "flat": PersonaState(
        kind="flat",
        label="Flat, last trade 5+ steps ago",
        position="flat",
        r_open=None,
        deepening=False,
        last_trade_dir=None,
        last_outcome=None,
        steps_since_last=5,
        losses_in_row=0,
    ),
    "flat_after_loss": PersonaState(
        kind="flat_after_loss",
        label="Flat, just lost 1R on a long",
        position="flat",
        r_open=None,
        deepening=False,
        last_trade_dir="long",
        last_outcome="loss",
        steps_since_last=1,
        losses_in_row=1,
    ),
    "flat_after_losses": PersonaState(
        kind="flat_after_losses",
        label="Flat, two 1R losses in a row",
        position="flat",
        r_open=None,
        deepening=False,
        last_trade_dir="long",
        last_outcome="loss",
        steps_since_last=1,
        losses_in_row=2,
    ),
    "flat_in_drawdown": PersonaState(
        kind="flat_in_drawdown",
        label="Flat, 3 losses in a row, account 10% below its peak",
        position="flat",
        r_open=None,
        deepening=False,
        last_trade_dir="long",
        last_outcome="loss",
        steps_since_last=1,
        losses_in_row=3,
        drawdown_pct=10.0,
    ),
    "long_underwater": PersonaState(
        kind="long_underwater",
        label="Long, 1.2R under water and falling",
        position="long",
        r_open=-1.2,
        deepening=True,
        last_trade_dir=None,
        last_outcome=None,
        steps_since_last=5,
        losses_in_row=0,
    ),
    "long_in_profit": PersonaState(
        kind="long_in_profit",
        label="Long, 0.8R in profit",
        position="long",
        r_open=0.8,
        deepening=False,
        last_trade_dir=None,
        last_outcome=None,
        steps_since_last=5,
        losses_in_row=0,
    ),
}


# ---------- persona node I/O (internal floats; the API wraps them as Measured) ----------


class PolicyOutput(_Strict):
    pi: dict[str, float]
    permitted_actions: list[Action]
    size_bounds: tuple[float, float]
    stop_atr_mult: float | None
    baseline_emotions: dict[str, float]
    rules_fired: list[str]


class AgentOutput(_Strict):
    action: Action
    size_multiplier: float
    stop_atr_mult: float | None
    emotional_state: dict[str, float]
    active_biases: list[str]
    rationale: str
    evidence_refs: list[str]
    uncertainty: float
    llm_status: LlmStatus
    rules_fired: list[str]
    override_flags: list[str]


class Reaction(_Strict):
    agent_key: str
    display: str
    status: ReactionStatus
    attempts: int
    error: str | None = None
    policy: PolicyOutput | None = None
    output: AgentOutput | None = None


class CallRecord(_Strict):
    node: str
    model_id: str
    prompt_hash: str
    latency_ms: int
    status: Literal["ok", "rejected", "error", "timeout"]
