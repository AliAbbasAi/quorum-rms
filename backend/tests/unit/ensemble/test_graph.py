"""Scenario facts, LLM guards, fallbacks and the graph on real fixture candles (fake LLM only)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from quorum.ensemble.graph import run_ensemble
from quorum.ensemble.guards import bad_numbers, numeric_guard
from quorum.ensemble.llm import FakeLLM, LLMError
from quorum.ensemble.meta import aggregate
from quorum.ensemble.scenario import as_of_ms, compute_facts
from quorum.ensemble.schemas import (
    ALL_PERSONAS,
    STATES,
    VS1_PERSONAS,
    AgentOutput,
    EventSpec,
    Reaction,
)
from tests.market_fixture import btc_bars

BARS = btc_bars()
AS_OF = int(BARS.close_time[400]) + 1
EVENT = EventSpec(
    id="fx",
    label="Fixture window",
    symbol="BTCUSDT",
    interval="15m",
    as_of=datetime.fromtimestamp(AS_OF / 1000, UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    window_days=3,
)


def test_facts_use_only_closed_bars() -> None:
    facts, mv, h = compute_facts(BARS, AS_OF)
    trimmed, mv2, h2 = compute_facts(BARS.slice(0, 401), AS_OF)
    assert h == h2 and facts == trimmed and mv == mv2  # later bars change nothing
    px = next(f for f in facts if f.id == "px")
    assert px.value is not None and px.value.value == pytest.approx(float(BARS.close[400]))
    assert px.value.data_origin == "real" and px.value.kind == "observed_finding"
    ret4 = next(f for f in facts if f.id == "ret_4h").value
    assert ret4 is not None
    assert ret4.value == pytest.approx(round((BARS.close[400] / BARS.close[384] - 1) * 100, 2))
    assert as_of_ms(EVENT) == AS_OF


def test_numeric_guard() -> None:
    assert numeric_guard("Price fell 4.08% to 68531.2", [-4.0812, 68531.2])
    assert numeric_guard("about 4% lower, on 2024-03-15 at 10:00", [-4.0812])
    assert not numeric_guard("price will hit 70000", [68531.2])
    assert bad_numbers("down 3.5%", [-4.08]) == ["3.5"]


def _answer(action: str = "STAND_ASIDE", **over: object) -> str:
    base = {
        "action": action,
        "size_multiplier": 1.0,
        "emotional_state": {
            "fear": 0.3,
            "greed": 0.2,
            "stress": 0.3,
            "confidence": 0.4,
            "regret": 0.1,
            "hope": 0.2,
        },
        "active_biases": [],
        "rationale": "The trend is down, so standing aside.",
        "evidence_refs": ["trend"],
        "uncertainty": 0.2,
    }
    base.update(over)
    return json.dumps(base)


def _from_prompt(make: object) -> object:
    """Build a valid answer from the prompt's baseline emotions (so the ±0.15 guard passes)."""

    def f(prompt: str) -> str:
        line = next(x for x in prompt.splitlines() if x.startswith("Baseline emotions:"))
        emo = {
            k: float(v)
            for k, v in (
                p.split() for p in line[len("Baseline emotions: ") :].rstrip(".").split(", ")
            )
        }
        allowed = next(x for x in prompt.splitlines() if x.startswith("Permitted actions:"))
        act = allowed[len("Permitted actions: ") :].rstrip(".").split(", ")[0]
        bounds = next(x for x in prompt.splitlines() if x.startswith("Size multiplier bounds:"))
        lo = float(bounds.split()[3])
        return _answer(act, emotional_state=emo, size_multiplier=lo)  # type: ignore[operator]

    return f


def test_policy_only_is_deterministic_and_complete() -> None:
    a = run_ensemble(EVENT, BARS, STATES["flat_after_loss"], "policy_only", 3, None)
    b = run_ensemble(EVENT, BARS, STATES["flat_after_loss"], "policy_only", 3, None)
    assert a == b and a.status == "complete" and a.coverage.value == 1.0
    assert tuple(r.agent_key for r in a.reactions) == ALL_PERSONAS
    assert all(r.output and r.output.llm_status == "not_used" for r in a.reactions)
    assert a.provenance.calls == [] and a.scenario.brief_source == "template"
    r0 = a.reactions[0]
    assert r0.output and r0.output.size_multiplier.data_origin == "synthetic"
    assert r0.output.size_multiplier.kind == "model_prediction"


def test_llm_valid_answers_are_used() -> None:
    llm = FakeLLM(
        {s: _from_prompt(None) for s in ("revenge_trader", "stable_professional", "hopium_holder")}
    )  # type: ignore[misc]
    res = run_ensemble(
        EVENT, BARS, STATES["flat_after_loss"], "policy_bounded_llm", 3, llm, VS1_PERSONAS
    )
    assert res.status == "complete"
    assert all(r.status == "ok" and r.output and r.output.llm_status == "ok" for r in res.reactions)
    assert res.scenario.brief_source == "template"  # no scripted brief -> template, run continues
    assert {c.node for c in res.provenance.calls} >= {"revenge_trader", "scenario_layer"}


@pytest.mark.parametrize(
    "bad",
    [
        {"action": "ADD"},  # not a flat action
        {"size_multiplier": 9.0},
        {
            "emotional_state": {
                "fear": 0.99,
                "greed": 0.0,
                "stress": 0.0,
                "confidence": 0.0,
                "regret": 0.0,
                "hope": 0.0,
            }
        },
        {"evidence_refs": ["made_up"]},
        {"active_biases": ["astrology"]},
        {"rationale": "Price will reach 99999 tomorrow."},
    ],
)
def test_guard_violation_retries_then_falls_back(bad: dict[str, object]) -> None:
    llm = FakeLLM({"stable_professional": [_answer(**bad), _answer(**bad)]})  # type: ignore[arg-type]
    res = run_ensemble(
        EVENT, BARS, STATES["flat"], "policy_bounded_llm", 3, llm, ("stable_professional",)
    )
    r = res.reactions[0]
    assert r.status == "policy_fallback" and r.attempts == 2
    assert (
        r.output
        and r.output.override_flags == ["policy_fallback"]
        and r.output.llm_status == "rejected"
    )
    top = max(r.permitted_actions, key=lambda a: r.pi[a].value or 0)
    assert r.output.action == top
    assert [c.status for c in res.provenance.calls if c.node == "stable_professional"] == [
        "rejected",
        "rejected",
    ]
    assert res.status == "complete"  # a fallback still answers


def test_timeout_and_failure_make_a_partial_run() -> None:
    def slow(_: str) -> str:
        raise LLMError("timed out", "timeout")

    llm = FakeLLM({"revenge_trader": slow, "stable_professional": _from_prompt(None)})  # type: ignore[dict-item]
    res = run_ensemble(EVENT, BARS, STATES["flat"], "policy_bounded_llm", 3, llm, VS1_PERSONAS)
    st = {r.agent_key: r.status for r in res.reactions}
    assert st == {
        "revenge_trader": "timeout",
        "stable_professional": "ok",
        "hopium_holder": "failed",
    }
    assert res.status == "partial" and res.coverage.value == pytest.approx(1 / 3, abs=1e-4)
    assert res.meta.aggregate.n_ok == 1


def test_llm_brief_and_narration_guarded() -> None:
    good_brief = "Fixture window: BTCUSDT moved over the last day."
    llm = FakeLLM(
        {
            "scenario_layer": [good_brief],
            "meta_agent": ["The Momentum Chaser agreed.", "All 3 personas answered."],
            "revenge_trader": _from_prompt(None),
            "stable_professional": _from_prompt(None),
            "hopium_holder": _from_prompt(None),
        }
    )  # type: ignore[dict-item]
    res = run_ensemble(EVENT, BARS, STATES["flat"], "policy_bounded_llm", 3, llm, VS1_PERSONAS)
    assert res.scenario.brief_source == "llm" and res.scenario.brief_text == good_brief
    assert res.meta.summary_source == "llm" and res.meta.summary_text == "All 3 personas answered."


def _r(key: str, action: str, size: float, fear: float) -> Reaction:
    emo = {"fear": fear, "greed": 0.2, "stress": 0.2, "confidence": 0.5, "regret": 0.1, "hope": 0.2}
    out = AgentOutput(
        action=action,
        size_multiplier=size,
        stop_atr_mult=None,
        emotional_state=emo,  # type: ignore[arg-type]
        active_biases=[],
        rationale="x",
        evidence_refs=["px"],
        uncertainty=0.1,
        llm_status="not_used",
        rules_fired=[],
        override_flags=[],
    )
    return Reaction(agent_key=key, display=key, status="ok", attempts=0, output=out)


def test_meta_aggregate_by_hand() -> None:
    rs = [
        _r("revenge_trader", "ENTER_LONG", 2.0, 0.6),
        _r("stable_professional", "STAND_ASIDE", 1.0, 0.2),
        _r("hopium_holder", "ENTER_LONG", 1.0, 0.4),
    ]
    agg = aggregate(rs)
    assert agg.mode_action == "ENTER_LONG" and agg.consensus == ["2 of 3 chose ENTER_LONG"]
    assert agg.action_share["ENTER_LONG"].value == pytest.approx(2 / 3, abs=1e-4)
    assert agg.size_mean.value == pytest.approx(4 / 3, abs=1e-4) and agg.size_median.value == 1.0
    import math

    h = -(2 / 3 * math.log(2 / 3) + 1 / 3 * math.log(1 / 3))
    assert agg.disagreement.value == pytest.approx(h / math.log(3), abs=1e-4)
    assert agg.polarization.value == pytest.approx(2 / 3, abs=1e-4)
    assert agg.emotion_mean["fear"].value == pytest.approx(0.4, abs=1e-4)
    assert agg.divergence == [
        "revenge_trader: ENTER_LONG vs benchmark STAND_ASIDE",
        "hopium_holder: ENTER_LONG vs benchmark STAND_ASIDE",
    ]
