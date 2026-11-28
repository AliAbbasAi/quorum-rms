"""Progress API (PD-4, D-042): read-only XP from finished simulator sessions."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from quorum.api.sim import SimView
from quorum.progress import ProgressOut, RunProgressOut
from tests.integration.test_sim_api import make_client, start
from tests.unit.schemas.test_measured_only import WHITELIST, numeric_violations

# D-042: XP, levels, streak and badge counts are game state, not measurements of the person
PROGRESS_WHITELIST = WHITELIST | {
    "ProgressOut.xp",
    "ProgressOut.level",
    "ProgressOut.level_start",
    "ProgressOut.next_level_at",
    "ProgressOut.sessions",
    "Streak.current",
    "Streak.best",
    "Award.count",
    "Award.points",
    "RunProgressOut.xp",
    "RunProgressOut.xp_before",
    "RunProgressOut.xp_after",
    "RunProgressOut.level_before",
    "RunProgressOut.level_after",
}


def test_progress_numbers_are_whitelisted_game_state() -> None:
    for model in (ProgressOut, RunProgressOut):
        assert [v for v in numeric_violations(model) if v not in PROGRESS_WHITELIST] == []


def play(client: TestClient, **body: object) -> SimView:
    """Enter with a stop and a target whenever flat, otherwise hold."""
    v = start(client, **body)
    while v.status == "active":
        assert v.decision_point is not None
        acts = v.decision_point.allowed_actions
        d: dict[str, object] = {"action": "HOLD", "confidence_1to5": 3}
        if "ENTER_LONG" in acts:
            d = {"action": "ENTER_LONG", "size_pct_equity": 25, "stop_atr_mult": 1.0, "target_r": 1}
        r = client.post(f"/api/sim/{v.run_id}/decide", json=d)
        assert r.status_code == 200, r.text
        v = SimView.model_validate(r.json())
    return v


def test_empty_then_one_session_then_its_summary(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    p0 = ProgressOut.model_validate(client.get("/api/progress").json())
    assert (p0.xp, p0.level, p0.sessions, p0.next_level_at) == (0, 1, 0, 50)
    assert not any(b.earned for b in p0.badges)

    active = start(client)
    assert client.get(f"/api/progress/runs/{active.run_id}").status_code == 404  # not finished

    v = play(client)
    p1 = ProgressOut.model_validate(client.get("/api/progress").json())
    assert p1.sessions == 1
    r = client.get(f"/api/progress/runs/{v.run_id}")
    assert r.status_code == 200, r.text
    rp = RunProgressOut.model_validate(r.json())
    assert rp.xp_before == 0 and rp.xp_after == rp.xp == p1.xp
    assert rp.xp == sum(a.points for a in rp.awards)
    assert rp.level_after == p1.level
    assert all(a.kind not in ("win", "pnl", "trades") for a in rp.awards)
    assert client.get("/api/progress/runs/nope").status_code == 404
