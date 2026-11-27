"""Ensemble API on the real candle fixture: config, candles, run, stored run, LLM mode gate."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from quorum.api.ensemble import FIXTURE_EVENT, EnsembleRunOut
from quorum.api.main import create_app
from quorum.api.sim_market import FileMarket
from quorum.ensemble.llm import FakeLLM, LLMClient
from tests.market_fixture import FIXTURE, FIXTURE_1M
from tests.unit.schemas.test_measured_only import WHITELIST, numeric_violations

META = {  # identifiers and run metadata, not metrics
    "EnsembleRunOut.result",
    "SimulationResult.seed",
    "ReactionOut.attempts",
    "Aggregate.n_ok",
    "CallRecord.latency_ms",
    "EventSpec.window_days",
    "PersonaState.r_open",
    "PersonaState.steps_since_last",
    "PersonaState.losses_in_row",
    "PersonaState.drawdown_pct",
}


def client(tmp_path: Path, llm: LLMClient | None = None) -> TestClient:
    app = create_app(
        db_url=f"sqlite:///{(tmp_path / 'e.sqlite').as_posix()}",
        uploads_dir=tmp_path / "up",
        sim_market=FileMarket([str(FIXTURE), str(FIXTURE_1M)]),
        llm_factory=lambda: llm,
    )
    return TestClient(app)


def test_config_lists_events_states_and_llm(tmp_path: Path) -> None:
    c = client(tmp_path).get("/api/ensemble/config").json()
    ids = [e["id"] for e in c["events"]]
    assert "ftx_2022_11" in ids and FIXTURE_EVENT in ids
    assert [s["id"] for s in c["states"]][:2] == ["flat", "flat_after_loss"]
    assert c["llm_available"] is False and c["llm_model"] is None


def test_candles_stop_at_as_of(tmp_path: Path) -> None:
    cs = client(tmp_path).get(f"/api/ensemble/events/{FIXTURE_EVENT}/candles").json()
    assert len(cs) > 200
    last_open = cs[-1]["time"] * 1000
    assert last_open + 900_000 <= int(FileMarket([str(FIXTURE_1M)]).files["1m"].close_time[-1]) + 1


def test_run_is_stored_and_measured_only(tmp_path: Path) -> None:
    cl = client(tmp_path)
    r = cl.post(
        "/api/ensemble/runs",
        json={"event_id": FIXTURE_EVENT, "state": "long_underwater", "seed": 4},
    )
    assert r.status_code == 200, r.text
    out = EnsembleRunOut.model_validate(r.json())
    assert out.result.status == "complete" and len(out.result.reactions) == 8
    again = cl.get(f"/api/ensemble/runs/{out.run_id}")
    assert (
        again.status_code == 200
        and EnsembleRunOut.model_validate(again.json()).result == out.result
    )
    bad = [p for p in numeric_violations(EnsembleRunOut) if p not in META | WHITELIST]
    assert bad == []


def test_llm_mode_needs_a_key_and_unknown_inputs_fail(tmp_path: Path) -> None:
    cl = client(tmp_path)
    r = cl.post(
        "/api/ensemble/runs", json={"event_id": FIXTURE_EVENT, "mode": "policy_bounded_llm"}
    )
    assert r.status_code == 409 and "ANTHROPIC_API_KEY" in r.json()["detail"]
    assert cl.post("/api/ensemble/runs", json={"event_id": "nope"}).status_code == 404
    assert (
        cl.post("/api/ensemble/runs", json={"event_id": FIXTURE_EVENT, "state": "x"}).status_code
        == 422
    )


def test_llm_mode_with_fake_client(tmp_path: Path) -> None:
    fake = FakeLLM({"scenario_layer": ["A short brief without numbers."]})
    cl = client(tmp_path, fake)
    assert cl.get("/api/ensemble/config").json()["llm_model"] == "fake-llm"
    r = cl.post(
        "/api/ensemble/runs", json={"event_id": FIXTURE_EVENT, "mode": "policy_bounded_llm"}
    )
    assert r.status_code == 200, r.text
    res = EnsembleRunOut.model_validate(r.json()).result
    assert res.scenario.brief_source == "llm"
    assert res.status == "failed"  # no persona answers scripted: each recorded as failed
    assert {x.status for x in res.reactions} == {"failed"}


def test_compare_routes(tmp_path: Path) -> None:
    from quorum.ensemble.comparator import Comparison

    cl = client(tmp_path)
    data = (
        Path(__file__).resolve().parents[3] / "data/synthetic/fixtures/loss_holding_n60_s7.csv"
    ).read_bytes()
    up = cl.post(
        "/api/uploads", files={"file": ("lh.csv", data, "application/octet-stream")}
    ).json()
    sess = cl.post(
        f"/api/uploads/{up['upload_id']}/ingest", json={"starting_balance": 10000}
    ).json()
    c = Comparison.model_validate(cl.get(f"/api/sessions/{sess['session_id']}/compare").json())
    assert c.method == "archetype_similarity" and c.gate_passed and c.top == "hopium_holder"
    assert cl.get("/api/sessions/nope/compare").status_code == 404
    sim = Comparison.model_validate(cl.get("/api/ensemble/compare/simulator").json())
    assert sim.method == "policy_fit" and not sim.gate_passed and sim.n_sessions == 0
    assert "more simulator decisions" in (sim.gate_reason or "")
    bad = [p for p in numeric_violations(Comparison) if p not in META | WHITELIST]
    assert bad == ["Comparison.n_sessions", "Comparison.n_scored", "Comparison.n_scenarios"]
