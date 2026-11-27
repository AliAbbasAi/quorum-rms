"""You vs personas (P6c, D-039): gates, recovery of known generators, labels, mapping."""

from __future__ import annotations

from pathlib import Path

import pytest

from quorum.ensemble.audit import play
from quorum.ensemble.comparator import (
    BENCHMARK,
    archetype_similarity,
    policy_fit,
    user_action,
)
from quorum.ensemble.schemas import load_persona
from quorum.ingestion.ingest import ingest_bytes
from quorum.report.build import build_report
from quorum.schemas.canonical import CanonicalSession
from quorum.sim.scenario import ScenarioSpec, build_context_for
from tests.market_fixture import btc_bars

FIX = Path(__file__).resolve().parents[4] / "data" / "synthetic" / "fixtures"
BARS = btc_bars()


def journal(name: str) -> CanonicalSession:
    return ingest_bytes((FIX / f"{name}_n60_s7.csv").read_bytes(), filename="x.csv").session


@pytest.mark.parametrize(
    ("profile", "top", "label"),
    [
        ("escalation", "revenge_trader", None),  # only one pattern measurable with enough evidence
        ("loss_holding", "hopium_holder", "primary"),
        ("clean", None, "none"),
    ],
)
def test_synthetic_histories_recover_their_pattern(
    profile: str, top: str | None, label: str | None
) -> None:
    s = journal(profile)
    c = archetype_similarity(s, build_report(s))
    assert c.gate_passed and c.label == label
    if top:
        assert c.scores[0].persona == top
    assert all(x.persona != BENCHMARK for x in c.scores)  # D-039: benchmark kept apart
    assert c.benchmark is not None and c.benchmark.similarity.kind == "score"
    assert c.benchmark.similarity.data_origin == "synthetic"


def test_gate_reasons_are_specific() -> None:
    s = journal("overtrading")
    c = archetype_similarity(s, build_report(s))
    assert not c.gate_passed and "more trading days" in (c.gate_reason or "")
    assert c.label is None and c.top is None and not any(x.shown for x in c.scores)
    assert c.summary.startswith("Not enough data")
    undated = s.model_copy(
        update={
            "trades": [
                t.model_copy(
                    update={"field_provenance": {**t.field_provenance, "closed_at": "missing"}}
                )
                for t in s.trades
            ]
        }
    )
    c2 = archetype_similarity(undated, build_report(s))
    assert "needs trade dates" in (c2.gate_reason or "")


def windows() -> list[tuple[ScenarioSpec, object]]:
    out = []
    for k, off in enumerate((0, 96, 192)):
        sp = ScenarioSpec(
            scenario_id=f"cmp{k}", symbol="BTCUSDT", start_ms=int(BARS.open_time[off]), seed=k
        )
        out.append((sp, BARS.between(sp.start_ms, sp.end_ms)))
    return out


@pytest.mark.parametrize("generator", ["revenge_trader", "hyper_scalper", "stable_professional"])
def test_policy_fit_recovers_the_persona_that_played(generator: str) -> None:
    """T1 synthetic recovery (METRICS.md §6): sessions played by a persona fit it best."""
    spec = load_persona(generator)
    pairs = []
    for sp, bars in windows():
        ctx = build_context_for(sp, bars)  # type: ignore[arg-type]
        for seed in (1, 2):
            run = play(spec, sp, bars, ctx, seed)  # type: ignore[arg-type]
            pairs.append((run.session, BARS))
    c = policy_fit(pairs)
    assert c.gate_passed and c.n_scenarios == 3 and c.n_scored >= 30
    assert c.top == generator, [(x.persona, x.similarity.value) for x in c.scores]
    assert c.scores[0].similarity.data_origin == "synthetic"


def test_policy_fit_gate_needs_three_scenarios() -> None:
    spec = load_persona("revenge_trader")
    sp, bars = windows()[0]
    run = play(spec, sp, bars, build_context_for(sp, bars), 1)  # type: ignore[arg-type]
    c = policy_fit([(run.session, BARS)])
    assert not c.gate_passed and "2 more simulator scenarios" in (c.gate_reason or "")
    assert c.label is None


def test_user_action_mapping() -> None:
    spec = load_persona("stable_professional")
    sp, bars = windows()[0]
    run = play(spec, sp, bars, build_context_for(sp, bars), 1)  # type: ignore[arg-type]
    d = run.session.decisions[0]
    assert user_action(d.model_copy(update={"action": "REDUCE"})) == "EXIT"
    assert user_action(d.model_copy(update={"action": "STAND_ASIDE"})) == "STAND_ASIDE"
    moved = d.model_copy(update={"action": "MOVE_STOP"})
    assert user_action(moved) == "HOLD"  # no stop before: nothing was loosened
