"""Simulator API on real BTC candles (fixture): start -> decide -> finish -> report -> prop."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from quorum.api.main import create_app
from quorum.api.sim import SimView
from quorum.market.bars import Bars
from quorum.schemas.prop import PropResult
from quorum.schemas.report import Report
from quorum.sim.scenario import ScenarioSpec
from tests.market_fixture import btc_bars
from tests.unit.schemas.test_measured_only import WHITELIST, numeric_violations

BARS = btc_bars()


def picker(seed: int, symbol: str | None, n_dps: int) -> ScenarioSpec:
    return ScenarioSpec(
        scenario_id=f"BTC-fixture-s{seed}",
        symbol="BTCUSDT",
        start_ms=int(BARS.open_time[0]),
        seed=seed,
        n_dps=min(n_dps, 80),  # the 480-candle fixture fits 96 + 80 x 4 + 32
    )


def loader(spec: ScenarioSpec) -> Bars:
    return BARS.between(spec.start_ms, spec.end_ms)


def broken(spec: ScenarioSpec) -> Bars:
    raise OSError("offline")


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(
        db_url=f"sqlite:///{(tmp_path / 'test.sqlite').as_posix()}",
        uploads_dir=tmp_path / "uploads",
        bars_loader=loader,
        scenario_picker=picker,
    )
    return TestClient(app)


def start(client: TestClient, **body: object) -> SimView:
    r = client.post(
        "/api/sim", json={"seed": 1, "data_origin": "synthetic", "mode": "guided", **body}
    )
    assert r.status_code == 200, r.text
    return SimView.model_validate(r.json())


def test_start_shows_only_warmup_with_shifted_time(client: TestClient) -> None:
    v = start(client)
    assert v.status == "active" and len(v.candles) == 96  # warm-up bars up to the first DP
    assert v.decision_point is not None and v.decision_point.number == 1
    assert v.decision_point.allowed_actions == ["ENTER_LONG", "ENTER_SHORT", "STAND_ASIDE"]
    real = datetime.fromtimestamp(int(BARS.open_time[0]) / 1000, tz=UTC)
    shown = datetime.fromtimestamp(v.candles[0].time, tz=UTC)
    assert shown.year != real.year  # the real period is hidden
    assert (shown.weekday(), shown.time()) == (real.weekday(), real.time())  # weekday kept
    assert v.candles[-1].close == pytest.approx(float(BARS.close[95]))
    raw = client.get(f"/api/sim/{v.run_id}").text
    for hidden in ("setup_quality", "vol_regime", "trend", "move_atr", "seed"):
        assert hidden not in raw


def test_full_run_to_report_and_exact_prop_check(client: TestClient) -> None:
    v = start(client)
    rng = np.random.default_rng(5)
    while v.status == "active":
        assert v.decision_point is not None
        acts = v.decision_point.allowed_actions
        a = str(rng.choice(acts))
        d: dict[str, object] = {"action": a, "confidence_1to5": 3}
        if a.startswith("ENTER"):
            d |= {"size_pct_equity": 50, "stop_atr_mult": 2.0, "target_r": 2}
        elif a == "ADD":
            d["size_pct_equity"] = 25
        elif a == "REDUCE":
            d["reduce_fraction"] = 50
        elif a == "MOVE_STOP":
            d["stop_atr_mult"] = 1.0
        r = client.post(f"/api/sim/{v.run_id}/decide", json=d)
        assert r.status_code == 200, r.text
        v = SimView.model_validate(r.json())
        assert len(v.candles) <= 96 + 40 * 4  # never past the trading window
    assert v.status == "finished" and v.session_id == v.run_id
    assert client.post(f"/api/sim/{v.run_id}/decide", json={"action": "HOLD"}).status_code == 409

    sess = client.get(f"/api/sessions/{v.session_id}").json()
    assert sess["preset"] == "simulator" and sess["data_origin"] == "synthetic"
    rep = Report.model_validate(client.get(f"/api/sessions/{v.session_id}/report").json())
    ids = {f.id for f in rep.behavioral}
    assert {"F13", "F14", "F16", "F19", "F20", "F21", "F22"} <= ids
    f16 = next(f for f in rep.behavioral if f.id == "F16")
    assert f16.measured.status == "computed"  # 40+ timed decisions

    r = client.post(
        f"/api/sessions/{v.session_id}/prop",
        json={"profile_id": "ftmo_2step", "account_size": 100000, "paths": 200},
    )
    assert r.status_code == 200, r.text
    pr = PropResult.model_validate(r.json())
    assert any("Simulator session" in n for n in pr.notes)
    assert "max_open_risk" not in pr.not_evaluable


def test_errors(client: TestClient, tmp_path: Path) -> None:
    v = start(client)
    assert client.post(f"/api/sim/{v.run_id}/decide", json={"action": "EXIT"}).status_code == 400
    assert client.post("/api/sim", json={"profile_id": "nope"}).status_code == 404
    assert client.get("/api/sim/missing").status_code == 404
    end = SimView.model_validate(client.post(f"/api/sim/{v.run_id}/end").json())
    assert end.status == "finished" and end.session_id
    off = TestClient(
        create_app(
            db_url=f"sqlite:///{(tmp_path / 'b.sqlite').as_posix()}",
            uploads_dir=tmp_path / "u2",
            bars_loader=broken,
            scenario_picker=picker,
        )
    )
    assert off.post("/api/sim", json={"seed": 9}).status_code == 503


def test_live_limits_shown_when_playing_a_profile(client: TestClient) -> None:
    v = start(client, profile_id="breakout_turbo", account_size=5000)
    assert v.limits is not None and v.limits.profile_id == "breakout_turbo"
    r = client.post(
        f"/api/sim/{v.run_id}/decide",
        json={"action": "ENTER_LONG", "size_pct_equity": 100, "stop_atr_mult": 1.0},
    )
    w = SimView.model_validate(r.json())
    assert w.limits is not None and w.limits.max_loss_floor == pytest.approx(5000 * 0.97)
    assert any(m.kind == "entry" for m in w.markers)


# D-028: live account state while playing is simulator bookkeeping (a broker screen), plus
# candles (chart series), counts and configured options. Metrics come from the report.
SIM_WHITELIST = WHITELIST | {
    "SimView.leverage",
    "SimView.max_leverage",
    "SimView.available",
    "PositionOut.liquidation_price",
    "PositionOut.margin",
    "OpenOrderOut.price",
    "OpenOrderOut.qty",
    "OpenOrderOut.stop_price",
    "OpenOrderOut.target_price",
    "SimView.first_index",
    "SimView.candles_shown",
    "SimView.window_candles",
    "Candle.time",
    "Candle.open",
    "Candle.high",
    "Candle.low",
    "Candle.close",
    "Marker.time",
    "Marker.price",
    "OptionsOut.size_pct_equity",
    "OptionsOut.stop_atr_mult",
    "OptionsOut.target_r",
    "OptionsOut.reduce_fraction",
    "DecisionPointOut.number",
    "DecisionPointOut.scheduled_index",
    "DecisionPointOut.n_scheduled",
    "PositionOut.qty",
    "PositionOut.avg_entry",
    "PositionOut.stop",
    "PositionOut.target",
    "PositionOut.unrealized",
    "PositionOut.adds",
    "AccountOut.account_size",
    "AccountOut.balance",
    "AccountOut.equity",
    "LimitsOut.account_size",
    "LimitsOut.daily_floor",
    "LimitsOut.max_loss_floor",
    "LimitsOut.open_risk_floor",
    "LimitsOut.breach_value_pct",
    "LimitsOut.breach_limit_pct",
    "ClosedTradeOut.opened",
    "ClosedTradeOut.closed",
    "ClosedTradeOut.entry_price",
    "ClosedTradeOut.exit_price",
    "ClosedTradeOut.net_pnl",
    "SimView.decisions_made",
}


def test_sim_view_numbers_are_whitelisted_state() -> None:
    assert [v for v in numeric_violations(SimView) if v not in SIM_WHITELIST] == []


def test_offline_candle_file_for_e2e(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.market_fixture import FIXTURE

    monkeypatch.setenv("QUORUM_SIM_BARS_CSV", str(FIXTURE))
    c = TestClient(
        create_app(
            db_url=f"sqlite:///{(tmp_path / 'c.sqlite').as_posix()}", uploads_dir=tmp_path / "u3"
        )
    )
    r = c.post("/api/sim", json={"seed": 2})
    assert r.status_code == 200, r.text
    assert len(SimView.model_validate(r.json()).candles) == 96


def test_free_play_runs_orders_and_reveals_one_candle_at_a_time(client: TestClient) -> None:
    r = client.post("/api/sim", json={"seed": 3, "data_origin": "synthetic"})
    v = SimView.model_validate(r.json())
    run = v.run_id
    assert v.mode == "free" and v.decision_point is None and len(v.candles) == 96
    assert v.candles_shown == 0 and v.leverage == 10 and v.max_leverage == 20
    assert client.post(f"/api/sim/{run}/decide", json={"action": "HOLD"}).status_code == 400
    price = v.candles[-1].close
    r = client.post(
        f"/api/sim/{run}/order", json={"side": "buy", "notional": 90000, "stop_price": price * 0.99}
    )
    assert r.status_code == 200, r.text
    v = SimView.model_validate(r.json())
    assert v.position is not None and v.position.avg_entry == pytest.approx(price)
    assert v.position.liquidation_price is not None and v.position.liquidation_price < price
    entry = next(m for m in v.markers if m.kind == "entry")
    assert entry.price == pytest.approx(price) and entry.time == v.candles[-1].time
    # one-way mode: selling more than the long flips it short
    qty = v.position.qty
    v = SimView.model_validate(
        client.post(f"/api/sim/{run}/order", json={"side": "sell", "qty": qty * 1.5}).json()
    )
    assert v.position is not None and v.position.side == "short"
    assert v.position.qty == pytest.approx(qty * 0.5) and len(v.trades) == 1
    bad = client.post(f"/api/sim/{run}/tpsl", json={"stop_price": price * 0.5})
    assert bad.status_code == 400 and "stop loss must be above" in bad.json()["detail"]
    ok = client.post(f"/api/sim/{run}/tpsl", json={"stop_price": price * 1.05})
    assert SimView.model_validate(ok.json()).position.stop == pytest.approx(price * 1.05)  # type: ignore[union-attr]
    # resting orders: place, modify, cancel
    lim = client.post(
        f"/api/sim/{run}/order",
        json={"side": "sell", "type": "limit", "price": price * 1.2, "qty": 0.01},
    )
    v = SimView.model_validate(lim.json())
    oid = v.open_orders[0].id
    v = SimView.model_validate(
        client.patch(f"/api/sim/{run}/orders/{oid}", json={"price": price * 1.3}).json()
    )
    assert v.open_orders[0].price == pytest.approx(price * 1.3)
    v = SimView.model_validate(client.delete(f"/api/sim/{run}/orders/{oid}").json())
    assert v.open_orders == []
    v = SimView.model_validate(client.post(f"/api/sim/{run}/close", json={"pct": 100}).json())
    assert v.position is None and len(v.trades) == 2
    assert client.post(f"/api/sim/{run}/leverage", json={"leverage": 30}).status_code == 400

    r = client.post(f"/api/sim/{run}/advance?from_bar=96", json={"bars": 1})
    w = SimView.model_validate(r.json())
    assert w.first_index == 96 and len(w.candles) == 1 and w.candles_shown == 1  # only the new one
    while w.status == "active":
        w = SimView.model_validate(
            client.post(f"/api/sim/{run}/advance?from_bar=400", json={"bars": 20}).json()
        )
    assert w.status == "finished" and w.session_id
    rep = Report.model_validate(client.get(f"/api/sessions/{w.session_id}/report").json())
    f16 = next(f for f in rep.behavioral if f.id == "F16")
    assert f16.measured.status == "not_computable"  # speed-dependent in free play
    f14 = next(f for f in rep.behavioral if f.id == "F14")
    assert f14.measured.status != "not_computable"  # observation points stand in for DPs
