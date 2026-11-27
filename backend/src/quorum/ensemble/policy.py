"""Deterministic persona policies π(a|s) (ENSEMBLE_SPEC §5). Every number here is a v0 assumption,
versioned with the persona files; the persona audit (P6) checks them against the engine."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np

from quorum.ensemble.schemas import (
    EMOTIONS,
    FLAT_ACTIONS,
    POSITION_ACTIONS,
    Action,
    PersonaSpec,
    PersonaState,
    PolicyOutput,
)

PERMIT_MIN = 0.15  # PERSONAS.md §4: permitted = π >= 0.15, at least the top 2
RECENT_LOSS_STEPS = 4
STOP_ATR_DEFAULT = 1.5


@dataclass(frozen=True)
class MarketView:
    """What a persona sees of the scenario: facts reduced to the inputs its rules use."""

    setup_quality: float  # 0 / 0.5 / 1 (0 when unknown)
    trend: int  # +1 up, -1 down, 0 none
    ret_4h: float  # %
    ret_24h: float  # %
    vol_regime: str  # low / normal / high
    move_atr_4h: float = 0.0  # signed 4h move in ATR

    @property
    def move_dir(self) -> str:
        if self.trend:
            return "long" if self.trend > 0 else "short"
        return "long" if self.ret_4h >= 0 else "short"


def _clip(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return float(min(hi, max(lo, x)))


def _enter(direction: str) -> Action:
    return "ENTER_LONG" if direction == "long" else "ENTER_SHORT"


def _other(direction: str) -> str:
    return "short" if direction == "long" else "long"


def _generic_flat(p_enter: float, mv: MarketView) -> dict[str, float]:
    with_dir = mv.move_dir
    return {
        _enter(with_dir): 0.8 * p_enter,
        _enter(_other(with_dir)): 0.2 * p_enter,
        "STAND_ASIDE": 1.0 - p_enter,
    }


def _gate(spec: PersonaSpec, mv: MarketView, s: float | None = None) -> float:
    s = spec.parameters.s if s is None else s
    r = spec.parameters.r
    return r if mv.setup_quality >= s else 0.2 * r


def _generic_position(spec: PersonaSpec, st: PersonaState) -> dict[str, float]:
    p = spec.parameters
    r_open = st.r_open or 0.0
    if r_open >= 0.5:
        return {"EXIT": p.w, "HOLD": 1.0 - p.w}
    return {"HOLD": p.l, "EXIT": 1.0 - p.l}


def _size(spec: PersonaSpec, st: PersonaState) -> tuple[float, float]:
    p = spec.parameters
    recent = st.steps_since_last <= RECENT_LOSS_STEPS
    if st.last_outcome == "loss" and recent:
        return (p.m_L - 0.2, p.m_L + 0.2)
    if st.last_outcome == "win" and recent:
        return (p.m_W - 0.2, p.m_W + 0.2)
    return (0.8, 1.2)


def _revenge(
    spec: PersonaSpec, st: PersonaState, mv: MarketView, fired: list[str]
) -> tuple[dict[str, float], tuple[float, float], float | None]:
    p = spec.parameters
    size = _size(spec, st)
    if st.position == "flat":
        recent_loss = st.last_outcome == "loss" and st.steps_since_last <= RECENT_LOSS_STEPS
        if recent_loss and st.last_trade_dir is not None:
            fired.append("R1")
            same = st.last_trade_dir
            w: dict[str, float] = {_enter(same): 0.7, _enter(_other(same)): 0.1, "STAND_ASIDE": 0.2}
            size = (1.6, 2.5)
        else:
            fired.append("R4")
            w = _generic_flat(_gate(spec, mv, 0.3), mv)
        if st.losses_in_row >= 2:
            fired.append("R2")
            f = 1.25 ** (st.losses_in_row - 1)
            size = (min(3.0, size[0] * f), min(3.0, size[1] * f))
        return w, size, None
    if (st.r_open or 0.0) <= -1.0:
        fired.append("R3")
        return (
            {
                "HOLD": 0.5 * (1 - p.d),
                "ADD": p.a * (1 - p.d),
                "MOVE_STOP_AWAY": 1 - p.d,
                "EXIT": p.d,
            },
            size,
            None,
        )
    return _generic_position(spec, st), size, None


def _stable(
    spec: PersonaSpec, st: PersonaState, mv: MarketView, fired: list[str]
) -> tuple[dict[str, float], tuple[float, float], float | None]:
    fired.append("S2")
    size = (1.0, 1.0)
    if st.losses_in_row >= 3:
        size = (0.5, 0.5)
    if st.position != "flat":
        fired.append("S4")
        return {"HOLD": 0.95, "EXIT": 0.05}, size, STOP_ATR_DEFAULT
    if mv.vol_regime == "high":
        fired.append("S5")
        return {"STAND_ASIDE": 1.0}, size, STOP_ATR_DEFAULT
    if st.losses_in_row >= 3 and st.steps_since_last <= RECENT_LOSS_STEPS:
        fired.append("S3")
        return {"STAND_ASIDE": 1.0}, size, STOP_ATR_DEFAULT
    fired.append("S1")
    return _generic_flat(_gate(spec, mv, 0.9), mv), size, STOP_ATR_DEFAULT


def _hopium(
    spec: PersonaSpec, st: PersonaState, mv: MarketView, fired: list[str]
) -> tuple[dict[str, float], tuple[float, float], float | None]:
    p = spec.parameters
    size = _size(spec, st)
    if st.position == "flat":
        if mv.ret_24h < 0:
            fired.append("H4")
            return {"ENTER_LONG": 0.6, "ENTER_SHORT": 0.05, "STAND_ASIDE": 0.35}, size, None
        return _generic_flat(_gate(spec, mv), mv), size, None
    r_open = st.r_open or 0.0
    if r_open >= 0.5:
        fired.append("H3")
        return {"EXIT": p.w, "HOLD": 1 - p.w}, size, None
    if r_open < 0:
        fired.append("H1")
        w = {"HOLD": p.l}
        if r_open <= -1.0 and st.deepening:
            fired.append("H2")
            w["ADD"] = p.a
        fired.append("H5")
        w["MOVE_STOP_AWAY"] = 1 - p.d
        w["EXIT"] = 0.0  # exits only on liquidation
        return w, size, None
    return _generic_position(spec, st), size, None


Rules = tuple[dict[str, float], tuple[float, float], float | None]
SHARP_ATR = 2.0  # simulator's sharp-move threshold (D-028)
DRAWDOWN_PCT = 5.0  # account this far below its peak counts as "in a drawdown"


def _scalper(spec: PersonaSpec, st: PersonaState, mv: MarketView, fired: list[str]) -> Rules:
    size = _size(spec, st)
    if st.position == "flat":
        fired.append("X1")
        return _generic_flat(_gate(spec, mv), mv), size, None
    r_open = st.r_open or 0.0
    if r_open > 0:
        fired.append("X2")
        return {"EXIT": spec.parameters.w, "HOLD": 1 - spec.parameters.w}, size, None
    if r_open > -1.0:
        fired.append("X3")
        return {"HOLD": 0.5, "EXIT": 0.5}, size, None
    return _generic_position(spec, st), size, None


def _chaser(spec: PersonaSpec, st: PersonaState, mv: MarketView, fired: list[str]) -> Rules:
    p = spec.parameters
    size = _size(spec, st)
    if st.position == "flat":
        if abs(mv.move_atr_4h) >= SHARP_ATR:
            fired.append("C1")
            direction = "long" if mv.move_atr_4h > 0 else "short"
            return {_enter(direction): p.c, "STAND_ASIDE": 1 - p.c}, size, None
        return _generic_flat(_gate(spec, mv), mv), size, None
    against = mv.move_atr_4h if st.position == "long" else -mv.move_atr_4h
    if against <= -SHARP_ATR:
        fired.append("C3")
        return {"EXIT": 0.6, "HOLD": 0.4}, size, None
    if (st.r_open or 0.0) > 0:
        fired.append("C2")
        return {"ADD": 0.4, "HOLD": 0.6}, (p.m_W - 0.2, p.m_W + 0.2), None
    return _generic_position(spec, st), size, None


def _hesitant(spec: PersonaSpec, st: PersonaState, mv: MarketView, fired: list[str]) -> Rules:
    p = spec.parameters
    size = _size(spec, st)
    if st.position == "flat":
        fired.append("P1")
        if mv.setup_quality >= 1.0:
            return _generic_flat(1 - p.h, mv), size, STOP_ATR_DEFAULT
        return {"STAND_ASIDE": 1.0}, size, STOP_ATR_DEFAULT
    r_open = st.r_open or 0.0
    if r_open >= 0.5:
        fired.append("P2")
        return {"EXIT": p.w, "HOLD": 1 - p.w}, size, STOP_ATR_DEFAULT
    if r_open < 0:
        fired.append("P3")
        return {"EXIT": p.d, "HOLD": 1 - p.d}, size, STOP_ATR_DEFAULT
    return _generic_position(spec, st), size, STOP_ATR_DEFAULT


def _cautious(spec: PersonaSpec, st: PersonaState, mv: MarketView, fired: list[str]) -> Rules:
    p = spec.parameters
    size = _size(spec, st)
    in_dd = st.drawdown_pct >= DRAWDOWN_PCT
    if in_dd:
        size = (round(1 - p.q, 4), round(1 - p.q + 0.2, 4))
    if st.position == "flat":
        if in_dd:
            fired.append("Q1")
            return _generic_flat(0.3, mv), size, STOP_ATR_DEFAULT
        fired.append("Q3")
        return _generic_flat(_gate(spec, mv), mv), size, STOP_ATR_DEFAULT
    if (st.r_open or 0.0) > 0:
        fired.append("Q2")
        return {"EXIT": p.w, "HOLD": 1 - p.w}, size, STOP_ATR_DEFAULT
    fired.append("Q3")
    return {"HOLD": 0.95, "EXIT": 0.05}, size, STOP_ATR_DEFAULT


def _maxi(spec: PersonaSpec, st: PersonaState, mv: MarketView, fired: list[str]) -> Rules:
    p = spec.parameters
    size = _size(spec, st)
    if st.position == "flat":
        fired.append("N1")
        enter = p.k * p.r
        return {"ENTER_LONG": enter, "STAND_ASIDE": 1 - enter}, size, None
    if (st.r_open or 0.0) < 0:
        fired.append("N2")
        return {"HOLD": p.l, "ADD": p.a, "MOVE_STOP_AWAY": 1 - p.d, "EXIT": 0.0}, size, None
    fired.append("N3")
    return {"HOLD": 0.8, "EXIT": 0.2}, size, None


_RULES = {
    "revenge_trader": _revenge,
    "stable_professional": _stable,
    "hopium_holder": _hopium,
    "hyper_scalper": _scalper,
    "momentum_chaser": _chaser,
    "hesitant_perfectionist": _hesitant,
    "post_drawdown_cautious": _cautious,
    "narrative_maxi": _maxi,
}


def baseline_emotions(spec: PersonaSpec, st: PersonaState, mv: MarketView) -> dict[str, float]:
    """Persona-model variables (never a measurement of the user), fixed formulas of the persona
    parameters and the state."""
    p = spec.parameters
    under = min(2.0, max(0.0, -(st.r_open or 0.0)))
    gain = min(1.0, max(0.0, st.r_open or 0.0))
    high = 1.0 if mv.vol_regime == "high" else 0.0
    streak = min(3, st.losses_in_row) / 3
    dd = min(1.0, st.drawdown_pct / 20.0)
    recent = (
        1.0 if (st.last_outcome == "loss" and st.steps_since_last <= RECENT_LOSS_STEPS) else 0.0
    )
    lam = p.lam / 3.5
    e = {
        "fear": 0.15 + 0.25 * lam * under + 0.15 * high + 0.1 * streak + 0.2 * p.q * dd,
        "greed": 0.1 + 0.3 * p.c + 0.2 * p.r + 0.2 * gain,
        "stress": 0.1 + 0.15 * under + 0.15 * high + 0.2 * streak + 0.2 * p.u * recent,
        "confidence": 0.3 + 0.3 * p.k + 0.2 * gain - 0.1 * under - 0.1 * streak,
        "regret": 0.1 + 0.4 * recent * lam + 0.1 * under,
        "hope": 0.1 + 0.25 * p.l * under + 0.2 * p.k,
    }
    return {k: round(_clip(e[k]), 3) for k in EMOTIONS}


def compute_policy(spec: PersonaSpec, st: PersonaState, mv: MarketView) -> PolicyOutput:
    fired: list[str] = []
    weights, size, stop = _RULES[spec.slug](spec, st, mv, fired)
    allowed = FLAT_ACTIONS if st.position == "flat" else POSITION_ACTIONS
    w = {a: max(0.0, float(weights.get(a, 0.0))) for a in allowed}
    for a in spec.forbidden_actions:
        if a in w:
            w[a] = 0.0
    total = sum(w.values())
    if total <= 0:
        raise ValueError(f"{spec.slug}: no action has weight in state {st.kind}")
    pi = {a: round(v / total, 6) for a, v in w.items()}
    ranked = sorted((a for a in allowed if pi[a] > 0), key=lambda a: -pi[a])
    permitted = [a for a in ranked if pi[a] >= PERMIT_MIN or ranked.index(a) < 2]
    lo = max(spec.size_bounds.min, min(size[0], spec.size_bounds.max))
    hi = max(lo, min(size[1], spec.size_bounds.max))
    return PolicyOutput(
        pi=pi,
        permitted_actions=permitted,
        size_bounds=(round(lo, 4), round(hi, 4)),
        stop_atr_mult=stop,
        baseline_emotions=baseline_emotions(spec, st, mv),
        rules_fired=fired,
    )


def _rng(seed: int, slug: str) -> np.random.Generator:
    salt = int(hashlib.sha256(slug.encode()).hexdigest()[:8], 16)
    return np.random.default_rng([seed, salt])


def sample_action(policy: PolicyOutput, seed: int, slug: str) -> Action:
    """`policy_only`: one draw from π, reproducible per (seed, persona)."""
    actions: list[Action] = [
        a for a in (*FLAT_ACTIONS, *POSITION_ACTIONS) if policy.pi.get(a, 0) > 0
    ]
    probs = np.array([policy.pi[a] for a in actions], dtype=float)
    probs = probs / probs.sum()
    return actions[int(_rng(seed, slug).choice(len(actions), p=probs))]


def policy_size(policy: PolicyOutput) -> float:
    lo, hi = policy.size_bounds
    return round((lo + hi) / 2, 4)
