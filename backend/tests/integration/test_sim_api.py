"""Simulator API on real BTC candles (fixture): start -> decide -> finish -> report -> prop."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from quorum.api.main import create_app
from quorum.api.sim import SimView
from quorum.api.sim_market import FileMarket
from quorum.market.bars import Bars
from quorum.schemas.prop import PropResult
from quorum.schemas.report import Report
from quorum.sim.scenario import ScenarioSpec
from tests.market_fixture import FIXTURE, FIXTURE_1M, btc_bars
from tests.unit.schemas.test_measured_only import WHITELIST, numeric_violations

BARS = btc_bars()


class Broken(FileMarket):
    def bars(self, spec: ScenarioSpec) -> Bars:
        raise OSError("offline")


def make_client(tmp_path: Path, name: str = "test", market: FileMarket | None = None) -> TestClient:
    app = create_app(
        db_url=f"sqlite:///{(tmp_path / f'{name}.sqlite').as_posix()}",
        uploads_dir=tmp_path / f"uploads-{name}",
        sim_market=market or FileMarket([str(FIXTURE), str(FIXTURE_1M)]),
    )
    return TestClient(app)


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    return make_client(tmp_path)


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
    listed = client.get("/api/sessions").json()
    assert [(x["session_id"], x["kind"]) for x in listed] == [(v.session_id, "simulator")]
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
    off = make_client(tmp_path, "b", Broken([str(FIXTURE), str(FIXTURE_1M)]))
    assert off.post("/api/sim", json={"seed": 9, "mode": "guided"}).status_code == 503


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
    # D-033: buffers and limit usage are live account state, like a broker screen
    "LimitsOut.daily_buffer",
    "LimitsOut.daily_buffer_pct",
    "LimitsOut.max_loss_buffer",
    "LimitsOut.max_loss_buffer_pct",
    "RiskStatusOut.max_positions",
    "RiskStatusOut.max_notional",
    "RiskStatusOut.notional_used",
    "RiskStatusOut.max_trades_per_day",
    "RiskStatusOut.trades_today",
    "RiskStatusOut.max_risk_pct",
    "Candle.volume",
    "SimView.replay_time",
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
    # CHART_SPEC §4: the position's fill history is trading state, like qty and entry
    "PositionOut.opened_time",
    "PositionOut.realized",
    "PositionFillOut.time",
    "PositionFillOut.qty",
    "PositionFillOut.price",
    "PositionFillOut.fee",
    "PositionFillOut.realized",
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
    monkeypatch.setenv("QUORUM_SIM_BARS_CSV", str(FIXTURE))
    c = TestClient(
        create_app(
            db_url=f"sqlite:///{(tmp_path / 'c.sqlite').as_posix()}", uploads_dir=tmp_path / "u3"
        )
    )
    r = c.post("/api/sim", json={"seed": 2, "mode": "guided"})
    assert r.status_code == 200, r.text
    assert len(SimView.model_validate(r.json()).candles) == 96


REPLAY_START = int(datetime(2024, 3, 14, tzinfo=UTC).timestamp())  # fixture day 4, seconds
MIN, HOUR = 60, 3600


def bt(client: TestClient, **body: object) -> SimView:
    r = client.post("/api/sim", json={"seed": 3, "data_origin": "synthetic", **body})
    assert r.status_code == 200, r.text
    return SimView.model_validate(r.json())


def post(client: TestClient, url: str, body: object | None = None, **q: object) -> SimView:
    qs = "&".join(f"{k}={v}" for k, v in q.items())
    r = client.post(f"{url}?{qs}", json=body)
    assert r.status_code == 200, r.text
    return SimView.model_validate(r.json())


def test_b01_backtest_opens_at_the_start_with_history(client: TestClient) -> None:
    v = bt(client)  # free mode, dates shown, starts after the 3-day warm-up of the 1m file
    assert v.mode == "free" and v.tf == "15m" and not v.dates_hidden
    assert v.replay_time == REPLAY_START and v.candles_shown == 0
    assert v.candles[-1].time + 15 * MIN == REPLAY_START  # last visible candle ends at the start
    assert len(v.candles) == 3 * 96  # the whole file before the start (shorter than 2 years, B15)
    assert v.window_candles == 1440  # one day fits in the file


def test_b02_b03_b04_partial_candles_switching_and_no_look_ahead(client: TestClient) -> None:
    v = bt(client)
    run = v.run_id
    price = v.candles[-1].close
    v = post(client, f"/api/sim/{run}/order", {"side": "buy", "notional": 5000}, tf="1h")
    v = post(client, f"/api/sim/{run}/advance", {"bars": 37}, tf="1h", tail=3)
    assert v.replay_time == REPLAY_START + 37 * MIN
    h = v.candles[-1]
    assert h.time == REPLAY_START  # the forming 1h candle: 00:00-00:36 only (B02)
    m = SimView.model_validate(client.get(f"/api/sim/{run}?tf=1m&tail=37").json())
    assert m.candles[0].time == REPLAY_START
    assert m.candles[-1].time == REPLAY_START + 36 * MIN
    assert h.high == max(c.high for c in m.candles) and h.close == m.candles[-1].close
    for tf in ("1m", "5m", "15m", "1h", "4h", "1d"):  # B03 same state, B04 nothing later
        w = SimView.model_validate(client.get(f"/api/sim/{run}?tf={tf}&tail=50").json())
        assert w.replay_time == v.replay_time and w.position is not None
        assert w.position.avg_entry == pytest.approx(price * 1.0001)  # 0.01% slippage (D-032)
        assert all(c.time < w.replay_time for c in w.candles)
    older = client.get(f"/api/sim/{run}/candles?tf=1m&before={REPLAY_START}&limit=5").json()
    assert [c["time"] for c in older] == [REPLAY_START - k * MIN for k in (5, 4, 3, 2, 1)]


def test_b05_scrolling_back_pages_through_history(client: TestClient) -> None:
    v = bt(client)
    first = v.candles[0].time
    page = client.get(f"/api/sim/{v.run_id}/candles?tf=1h&before={first}&limit=24").json()
    assert page == []  # the file starts there: nothing older exists, nothing invented
    mid = client.get(f"/api/sim/{v.run_id}/candles?tf=1h&before={REPLAY_START}&limit=24").json()
    assert len(mid) == 24 and mid[-1]["time"] == REPLAY_START - HOUR


def test_b06_b07_steps_and_jumps_check_every_minute(client: TestClient) -> None:
    v = bt(client)
    run = v.run_id
    v = post(client, f"/api/sim/{run}/advance", {"bars": 60}, tf="1h", tail=2)
    assert v.replay_time == REPLAY_START + HOUR  # "next candle" on 1h = 60 minutes (B06)
    price = v.candles[-1].close
    v = post(
        client,
        f"/api/sim/{run}/order",
        {"side": "buy", "notional": 5000, "stop_price": price * 0.999},
    )
    v = post(client, f"/api/sim/{run}/jump", {"to": "london"})
    assert len(v.trades) == 1 and v.trades[0].exit_reason == "stop"  # stopped inside the jump
    assert v.trades[0].exit_price == pytest.approx(price * 0.999, rel=1e-3)
    assert v.replay_time == REPLAY_START + 7 * HOUR  # landed at the London open
    v = post(client, f"/api/sim/{run}/jump", {"to": "day"})
    assert v.status == "finished" or v.replay_time == REPLAY_START + 24 * HOUR


def test_b09_b10_hidden_and_shown_dates(client: TestClient) -> None:
    hid = bt(client, dates="hidden")
    t = datetime.fromtimestamp(hid.replay_time, tz=UTC)
    real = datetime.fromtimestamp(REPLAY_START, tz=UTC)
    assert t.year != real.year and (t.weekday(), t.time()) == (real.weekday(), real.time())
    raw = client.get(f"/api/sim/{hid.run_id}?tf=1d").text
    assert "2024" not in raw and "17103" not in raw  # no real year, no real epoch seconds
    shown = bt(client)
    done = post(client, f"/api/sim/{shown.run_id}/end")
    rep = Report.model_validate(client.get(f"/api/sessions/{done.session_id}/report").json())
    assert any("real dates shown" in w for w in rep.warnings)


def test_backtest_runs_to_report_and_prop(client: TestClient) -> None:
    v = bt(client)
    run = v.run_id
    price = v.candles[-1].close
    v = post(client, f"/api/sim/{run}/order", {"side": "sell", "notional": 90000})
    assert v.position is not None and v.position.liquidation_price is not None
    v = post(client, f"/api/sim/{run}/order", {"side": "buy", "qty": v.position.qty * 2})
    assert v.position is not None and v.position.side == "long"  # flipped
    lim = post(
        client,
        f"/api/sim/{run}/order",
        {"side": "sell", "type": "limit", "price": price * 1.5, "qty": 0.01},
    )
    oid = lim.open_orders[0].id
    assert client.delete(f"/api/sim/{run}/orders/{oid}").status_code == 200
    while v.status == "active":
        v = post(client, f"/api/sim/{run}/advance", {"bars": 60}, tail=2)
    assert v.status == "finished" and v.session_id
    rep = Report.model_validate(client.get(f"/api/sessions/{v.session_id}/report").json())
    f14 = next(f for f in rep.behavioral if f.id == "F14")
    assert f14.measured.status != "not_computable"  # hourly observation points
    r = client.post(
        f"/api/sessions/{v.session_id}/prop",
        json={"profile_id": "ftmo_2step", "account_size": 100000, "paths": 200},
    )
    assert r.status_code == 200, r.text


def test_start_picker_preview_and_start_from_a_picked_candle(client: TestClient) -> None:
    r = client.get("/api/sim/preview?symbol=BTCUSDT&tf=1d&window_days=1")
    assert r.status_code == 200, r.text
    days = [c["time"] for c in r.json()]
    assert days == [REPLAY_START - k * 86_400 for k in (3, 2, 1, 0)] + [REPLAY_START + 86_400]
    picked = datetime.fromtimestamp(REPLAY_START, tz=UTC).isoformat()  # a click on the 4th candle
    v = bt(client, start=picked, window_days=1, symbol="BTCUSDT")
    assert v.replay_time == REPLAY_START
    assert client.get("/api/sim/preview?tf=1m").status_code == 422  # only 4h / 1d
