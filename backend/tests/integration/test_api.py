"""API integration: upload -> ingest -> session/trades/report -> prop, on a temp database."""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl
import pytest
from fastapi.testclient import TestClient

from quorum.api.main import create_app
from quorum.api.schemas import EquityOut, SessionListItem, SessionOut, TradesOut, UploadOut
from quorum.schemas.prop import PropResult, RuleSet
from quorum.schemas.report import Report
from tests.unit.schemas.test_measured_only import WHITELIST, numeric_violations

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "data" / "synthetic" / "fixtures" / "revenge_n60_s7.csv"


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(
        db_url=f"sqlite:///{(tmp_path / 'test.sqlite').as_posix()}",
        uploads_dir=tmp_path / "uploads",
    )
    return TestClient(app)


def upload(client: TestClient, name: str, data: bytes) -> dict:
    r = client.post("/api/uploads", files={"file": (name, data, "application/octet-stream")})
    assert r.status_code == 200, r.text
    return r.json()


def test_full_flow_on_detected_csv(client: TestClient) -> None:
    up = UploadOut.model_validate(upload(client, "revenge.csv", FIXTURE.read_bytes()))
    assert up.detected_preset == "generic_roundtrip" and not up.needs_mapping
    assert up.n_rows == 60 and len(up.sample_rows) == 5

    r = client.post(f"/api/uploads/{up.upload_id}/ingest", json={"starting_balance": 10000})
    assert r.status_code == 200, r.text
    sess = SessionOut.model_validate(r.json())
    assert sess.n_trades == 60 and sess.data_origin == "synthetic" and sess.report_id

    assert SessionOut.model_validate(client.get(f"/api/sessions/{sess.session_id}").json())
    listed = [SessionListItem.model_validate(x) for x in client.get("/api/sessions").json()]
    assert [(x.session_id, x.kind, x.title, x.n_trades) for x in listed] == [
        (sess.session_id, "upload", "revenge.csv", 60)
    ]
    trades = TradesOut.model_validate(client.get(f"/api/sessions/{sess.session_id}/trades").json())
    assert len(trades.trades) == 20 and trades.n_trades == 60
    assert trades.trades[0].field_provenance["entry_price"] == "reported"
    some = ",".join(t.trade_id for t in trades.trades[:3])
    picked = client.get(f"/api/sessions/{sess.session_id}/trades", params={"ids": some}).json()
    assert len(picked["trades"]) == 3

    eq = EquityOut.model_validate(client.get(f"/api/sessions/{sess.session_id}/equity").json())
    assert len(eq.points) == 60 and eq.start_balance == 10000
    all_trades = client.get(f"/api/sessions/{sess.session_id}/trades", params={"limit": 500})
    total = sum(t.net_pnl for t in TradesOut.model_validate(all_trades.json()).trades)
    assert eq.points[-1].balance == pytest.approx(10000 + total)

    rep = Report.model_validate(client.get(f"/api/sessions/{sess.session_id}/report").json())
    assert rep.n_trades == 60 and rep.data_origin == "synthetic"

    r = client.post(
        f"/api/sessions/{sess.session_id}/prop",
        json={"profile_id": "breakout_classic", "account_size": 5000, "paths": 200},
    )
    assert r.status_code == 200, r.text
    pr = PropResult.model_validate(r.json())
    assert pr.account_size == 5000 and pr.provenance is not None
    assert pr.notes[0].startswith("Independent practice simulation")
    assert len(pr.timeline) >= 1 and pr.timeline[0].max_loss_floor == pytest.approx(4700)


def test_xlsx_sequence_mapping_flow(client: TestClient) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["#", "Side", "Asset", "Size", "Entry", "Exit", "Net P&L $ (app)"])
    for i in range(1, 31):
        ws.append([i, "Long", "ZEC", 1.0, 100.0, 102.0 if i % 3 else 99.0, 2.0 if i % 3 else -1.0])
    buf = io.BytesIO()
    wb.save(buf)
    up = upload(client, "history.xlsx", buf.getvalue())
    assert up["needs_mapping"] is True and "net p&l $ (app)" in up["headers"]

    mapping = {
        "columns": {
            "trade_id": "#",
            "side": "side",
            "symbol": "asset",
            "quantity": "size",
            "entry_price": "entry",
            "exit_price": "exit",
            "realized_pnl": "net p&l $ (app)",
        },
        "time_mode": "sequence",
    }
    r = client.post(
        f"/api/uploads/{up['upload_id']}/ingest",
        json={"mapping": mapping, "starting_balance": 5000},
    )
    assert r.status_code == 200, r.text
    sess = r.json()
    assert sess["n_trades"] == 30 and any("no timestamps" in w for w in sess["warnings"])
    t = client.get(f"/api/sessions/{sess['session_id']}/trades").json()["trades"][0]
    assert t["opened_at"] is None and t["closed_at"] is None  # placeholders never shown


def test_errors(client: TestClient) -> None:
    r = client.post("/api/uploads", files={"file": ("x.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 415
    up = upload(client, "odd.csv", b"a,b,c\n1,2,3\n")
    assert up["needs_mapping"] is True
    r = client.post(f"/api/uploads/{up['upload_id']}/ingest", json={})
    assert r.status_code == 400
    bad = {"columns": {"symbol": "a", "side": "b"}}
    r = client.post(f"/api/uploads/{up['upload_id']}/ingest", json={"mapping": bad})
    assert r.status_code == 422
    assert "unmapped required fields" in r.json()["error"]
    assert client.get("/api/sessions/nope/report").status_code == 404
    assert client.post("/api/uploads/nope/ingest", json={}).status_code == 404


def test_prop_validation(client: TestClient) -> None:
    up = upload(client, "revenge.csv", FIXTURE.read_bytes())
    sid = client.post(f"/api/uploads/{up['upload_id']}/ingest", json={}).json()["session_id"]
    assert client.post(f"/api/sessions/{sid}/prop", json={"profile_id": "x"}).status_code == 404
    r = client.post(
        f"/api/sessions/{sid}/prop", json={"profile_id": "ftmo_2step", "sizing": "return_scaled"}
    )
    assert r.status_code == 400  # no starting balance


def test_profiles_listed(client: TestClient) -> None:
    profiles = [RuleSet.model_validate(p) for p in client.get("/api/profiles").json()]
    assert len(profiles) == 14
    assert sum(p.provenance is not None for p in profiles) == 11


def test_api_responses_have_no_bare_metrics() -> None:
    # D-024: imported-trade echo, configuration and chart series are whitelisted, not metrics
    allowed = WHITELIST | {
        "UploadOut.n_rows",
        "SessionOut.n_trades",
        "SessionListItem.n_trades",
        "SessionOut.starting_balance",
        "TradesOut.n_trades",
        "TradeOut.entry_price",
        "TradeOut.exit_price",
        "TradeOut.quantity",
        "TradeOut.notional",
        "TradeOut.fees",
        "TradeOut.net_pnl",
        "TradeOut.r_multiple",
        "PropResult.ruleset_version",
        "PropResult.account_size",
        "Breach.limit",
        "PhaseProgress.target_pct",
        "PhaseProgress.n_trading_days",
        "PhaseProgress.n_trades",
        "ConditionStatus.limit",
        "TimelinePoint.event",
        "TimelinePoint.balance",
        "TimelinePoint.daily_floor",
        "TimelinePoint.max_loss_floor",
        "EquityPoint.balance",
        "EquityOut.start_balance",
    }
    for model in (UploadOut, SessionOut, SessionListItem, TradesOut, Report, PropResult, EquityOut):
        assert [v for v in numeric_violations(model) if v not in allowed] == [], model.__name__
