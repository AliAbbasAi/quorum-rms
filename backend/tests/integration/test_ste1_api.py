"""STE-1 (D-032) through the API, on real 1m candles: accounts, ledger, events, lifecycle."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from quorum.api.sim import SimView
from quorum.api.sim_market import FileMarket
from tests.integration.test_sim_api import make_client
from tests.market_fixture import FIXTURE, FIXTURE_1M

START_MS = int(datetime(2024, 3, 14, tzinfo=UTC).timestamp() * 1000)
FUNDING = {START_MS + 8 * 3_600_000: 0.0001}  # 08:00 UTC on the replay day


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    return make_client(tmp_path, "ste", FileMarket([str(FIXTURE), str(FIXTURE_1M)], FUNDING))


def db_url(tmp_path: Path) -> str:
    return f"sqlite:///{(tmp_path / 'ste.sqlite').as_posix()}"


def post(c: TestClient, url: str, body: object | None = None) -> SimView:
    r = c.post(url, json=body)
    assert r.status_code == 200, r.text
    return SimView.model_validate(r.json())


def account(c: TestClient, size: float = 10_000) -> dict:  # type: ignore[type-arg]
    r = c.post("/api/accounts", json={"name": "Test", "starting_balance": size})
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def test_session_on_an_account_reconciles_through_the_ledger(client: TestClient) -> None:
    acc = account(client)
    v = post(client, "/api/sim", {"seed": 1, "data_origin": "synthetic", "account_id": acc["id"]})
    run = v.run_id
    assert v.account_id == acc["id"] and v.account.balance == 10_000
    v = post(client, f"/api/sim/{run}/order", {"side": "buy", "notional": 20_000})
    v = post(client, f"/api/sim/{run}/advance", {"bars": 600})  # past 08:00: funding settles
    v = post(client, f"/api/sim/{run}/close", {"pct": 100})
    v = post(client, f"/api/sim/{run}/end")
    a = client.get(f"/api/accounts/{acc['id']}").json()
    assert a["balance"] == pytest.approx(v.account.balance, abs=1e-6)  # account == session
    ledger = client.get(f"/api/accounts/{acc['id']}/ledger").json()
    kinds = [e["kind"] for e in ledger]
    assert kinds[0] == "deposit" and kinds.count("fee") == 2 and "funding" in kinds
    total = sum(e["amount"] for e in ledger)
    assert total == pytest.approx(a["balance"], abs=1e-6)
    assert all(
        abs(e["balance_after"] - sum(x["amount"] for x in ledger[: i + 1])) < 1e-6
        for i, e in enumerate(ledger)
    )
    fund = next(e for e in ledger if e["kind"] == "funding")
    assert fund["amount"] < 0  # a long pays a positive rate


def test_reset_keeps_history_and_restores_the_balance(client: TestClient) -> None:
    acc = account(client)
    v = post(client, "/api/sim", {"seed": 1, "data_origin": "synthetic", "account_id": acc["id"]})
    assert (
        client.post("/api/sim", json={"account_id": acc["id"]}).status_code == 409
    )  # one at a time
    assert client.post(f"/api/accounts/{acc['id']}/reset").status_code == 409  # session running
    post(client, f"/api/sim/{v.run_id}/order", {"side": "sell", "notional": 5000})
    post(client, f"/api/sim/{v.run_id}/end")
    before = client.get(f"/api/accounts/{acc['id']}/ledger").json()
    r = client.post(f"/api/accounts/{acc['id']}/reset").json()
    assert r["balance"] == pytest.approx(10_000) and r["reset_at"]
    after = client.get(f"/api/accounts/{acc['id']}/ledger").json()
    assert after[: len(before)] == before and after[-1]["kind"] == "reset"


def test_idempotency_and_recorded_rejections(client: TestClient) -> None:
    v = post(client, "/api/sim", {"seed": 1, "data_origin": "synthetic"})
    run = v.run_id
    body = {"side": "buy", "notional": 1000, "client_order_id": "abc-1"}
    post(client, f"/api/sim/{run}/order", body)
    post(client, f"/api/sim/{run}/order", body)  # the same click twice
    bad = client.post(
        f"/api/sim/{run}/order", json={"side": "buy", "type": "limit", "qty": 0.01, "price": 1e9}
    )
    assert bad.status_code == 200  # a buy limit above the price fills at once (taker)
    rej = client.post(f"/api/sim/{run}/order", json={"side": "sell", "qty": 1, "stop_price": 1})
    assert rej.status_code == 400 and "stop loss must be above" in rej.json()["detail"]
    orders = client.get(f"/api/sim/{run}/orders").json()
    assert [o["client_order_id"] for o in orders].count("abc-1") == 1
    last = orders[-1]
    assert last["status"] == "REJECTED"
    assert last["history"][-1]["reason"] == "stop loss must be above the price for a short"
    types = [e["event_type"] for e in client.get(f"/api/sim/{run}/events").json()]
    assert types[0] == "session_started" and "order_rejected" in types


def test_events_are_sequenced_and_append_only(client: TestClient, tmp_path: Path) -> None:
    v = post(client, "/api/sim", {"seed": 1, "data_origin": "synthetic"})
    run = v.run_id
    post(client, f"/api/sim/{run}/order", {"side": "buy", "notional": 1000, "stop_price": 1})
    assert (
        client.post(
            f"/api/sim/{run}/ui-event", json={"type": "timeframe_changed", "detail": "1h"}
        ).status_code
        == 204
    )
    assert client.post(f"/api/sim/{run}/ui-event", json={"type": "keystroke"}).status_code == 422
    post(client, f"/api/sim/{run}/advance", {"bars": 30})
    post(client, f"/api/sim/{run}/end")
    ev = client.get(f"/api/sim/{run}/events").json()
    assert [e["seq"] for e in ev] == list(range(1, len(ev) + 1))
    assert ev[-1]["event_type"] == "session_ended"
    assert any(
        e["event_type"] == "timeframe_changed" and e["payload"] == {"detail": "1h"} for e in ev
    )
    times = [e["event_time"] for e in ev if e["event_time"]]
    assert times == sorted(times)  # replay time never goes back
    eng = create_engine(db_url(tmp_path))
    with eng.connect() as c:
        for q in ("UPDATE session_events SET event_type='x'", "DELETE FROM account_ledger"):
            with pytest.raises(Exception, match="append-only"):
                c.execute(text(q))


def test_prop_breach_marks_the_account_until_reset(client: TestClient) -> None:
    acc = account(client)
    v = post(
        client,
        "/api/sim",
        {
            "seed": 1,
            "data_origin": "synthetic",
            "account_id": acc["id"],
            "profile_id": "breakout_turbo",
        },
    )
    run = v.run_id
    post(client, f"/api/sim/{run}/order", {"side": "buy", "notional": 100_000})  # 10x
    while v.status == "active":
        v = post(client, f"/api/sim/{run}/advance", {"bars": 60})
    assert v.status == "breached"
    a = client.get(f"/api/accounts/{acc['id']}").json()
    assert a["status"] == "breached"
    assert client.post("/api/sim", json={"account_id": acc["id"]}).status_code == 409
    assert client.post(f"/api/accounts/{acc['id']}/reset").json()["status"] == "active"
    types = [e["event_type"] for e in client.get(f"/api/sim/{run}/events").json()]
    assert "risk_breach" in types


def test_new_response_numbers_are_whitelisted_bookkeeping() -> None:
    from quorum.api.accounts import LedgerEntryOut, TradingAccountOut
    from quorum.api.sim import OrderRecordOut, SessionEventOut
    from tests.unit.schemas.test_measured_only import WHITELIST, numeric_violations

    # D-032: account and ledger state is bookkeeping (like a broker statement), not a metric
    allowed = WHITELIST | {
        "TradingAccountOut.starting_balance",
        "TradingAccountOut.balance",
        "TradingAccountOut.realized_pnl",
        "TradingAccountOut.fees",
        "TradingAccountOut.funding",
        "TradingAccountOut.sessions",
        "LedgerEntryOut.id",
        "LedgerEntryOut.amount",
        "LedgerEntryOut.balance_after",
        "OrderRecordOut.qty",
        "OrderRecordOut.price",
        "SessionEventOut.seq",
        "SessionEventOut.schema_version",
    }
    for m in (TradingAccountOut, LedgerEntryOut, OrderRecordOut, SessionEventOut):
        assert [v for v in numeric_violations(m) if v not in allowed] == [], m.__name__


def test_ste2_preview_limits_buffers_ledger_and_data_status(client: TestClient) -> None:
    from quorum.api.sim import LedgerLineOut
    from quorum.sim.free import OrderPreview
    from tests.unit.schemas.test_measured_only import WHITELIST, numeric_violations

    v = post(
        client,
        "/api/sim",
        {
            "seed": 1,
            "data_origin": "synthetic",
            "profile_id": "ftmo_2step",
            "risk_limits": {"max_notional": 30_000, "max_trades_per_day": 2, "max_risk_pct": 2},
        },
    )
    run = v.run_id
    assert v.risk is not None and (v.risk.max_notional, v.risk.trades_today) == (30_000, 0)
    assert v.data.funding == "available" and "mark price" in v.data.price_basis
    assert v.limits is not None and v.limits.daily_buffer == pytest.approx(500)  # FTMO 5% of 10k
    price = v.candles[-1].close
    p = OrderPreview.model_validate(
        client.post(
            f"/api/sim/{run}/order/preview", json={"side": "buy", "notional": 40_000}
        ).json()
    )
    assert not p.ok and "above your limit of 30,000" in (p.reason or "")
    p = OrderPreview.model_validate(
        client.post(
            f"/api/sim/{run}/order/preview",
            json={"side": "buy", "notional": 20_000, "stop_price": price * 0.995},
        ).json()
    )
    assert p.ok and p.fills_now and p.margin == pytest.approx(p.notional / 10)
    assert p.risk_pct is not None and p.risk_pct < 2
    assert client.get(f"/api/sim/{run}/orders").json() == []  # the preview stored nothing
    v = post(
        client,
        f"/api/sim/{run}/order",
        {"side": "buy", "notional": 20_000, "stop_price": price * 0.995},
    )
    assert v.risk is not None and v.risk.trades_today == 1 and v.risk.notional_used > 19_000
    lines = [LedgerLineOut.model_validate(x) for x in client.get(f"/api/sim/{run}/ledger").json()]
    assert [x.kind for x in lines] == ["fee"]  # the deposit belongs to the account, not the run
    allowed = WHITELIST | {
        "LedgerLineOut.amount",
        "LedgerLineOut.balance_after",
        "OrderPreview.qty",
        "OrderPreview.reference_price",
        "OrderPreview.notional",
        "OrderPreview.fee",
        "OrderPreview.margin",
        "OrderPreview.liquidation_price",
        "OrderPreview.risk_amount",
        "OrderPreview.risk_pct",
    }
    for m in (LedgerLineOut, OrderPreview):
        assert [x for x in numeric_violations(m) if x not in allowed] == [], m.__name__


def test_hidden_dates_also_hide_history_times(client: TestClient) -> None:
    v = post(client, "/api/sim", {"seed": 1, "data_origin": "synthetic", "dates": "hidden"})
    post(client, f"/api/sim/{v.run_id}/order", {"side": "buy", "notional": 1000})
    raw = (
        client.get(f"/api/sim/{v.run_id}/events").text
        + client.get(f"/api/sim/{v.run_id}/ledger").text
    )
    assert "2024" not in raw and "17103" not in raw  # no real year, no real epoch ms


def test_history_times_are_marked_utc(client: TestClient) -> None:
    v = post(client, "/api/sim", {"seed": 1, "data_origin": "synthetic"})
    post(client, f"/api/sim/{v.run_id}/order", {"side": "buy", "notional": 1000})
    ev = client.get(f"/api/sim/{v.run_id}/events").json()
    led = client.get(f"/api/sim/{v.run_id}/ledger").json()
    stamps = [e["event_time"] for e in ev] + [x["event_time"] for x in led]
    assert stamps and all(s.endswith(("Z", "+00:00")) for s in stamps)  # browsers must not guess
    fill = next(e for e in ev if e["event_type"] == "fill")
    assert fill["event_time"].startswith("2024-03-13T23:59")  # the close the market order used


def test_ste3_session_and_account_analytics(client: TestClient) -> None:
    from quorum.engine.analytics import AnalyticsOut, CostsOut, DayOut, EquityPointOut, GroupOut
    from tests.unit.schemas.test_measured_only import WHITELIST, numeric_violations

    acc = account(client)
    for side in ("buy", "sell"):  # two sessions on one account
        v = post(
            client, "/api/sim", {"seed": 1, "data_origin": "synthetic", "account_id": acc["id"]}
        )
        post(client, f"/api/sim/{v.run_id}/order", {"side": side, "notional": 20_000})
        post(client, f"/api/sim/{v.run_id}/advance", {"bars": 120})
        post(client, f"/api/sim/{v.run_id}/close", {"pct": 100})
        last = post(client, f"/api/sim/{v.run_id}/end")
    one = AnalyticsOut.model_validate(
        client.get(f"/api/sessions/{last.session_id}/analytics").json()
    )
    assert one.scope == "session" and one.trades == 1
    assert one.costs.slippage.status == "computed" and (one.costs.slippage.value or 0) > 0
    a = AnalyticsOut.model_validate(client.get(f"/api/accounts/{acc['id']}/analytics").json())
    assert a.scope == "account" and a.trades == 2 and a.start_balance == 10_000
    bal = client.get(f"/api/accounts/{acc['id']}").json()["balance"]
    assert a.equity[-1].balance == pytest.approx(bal, abs=1e-6)  # account curve ends at the ledger
    assert {g.key for g in a.groups if g.by == "side"} == {"long", "short"}
    assert a.costs.net_pnl.value == pytest.approx(bal - 10_000, abs=1e-6)
    assert "2 finished sessions" in a.notes[-1]
    client.post(f"/api/accounts/{acc['id']}/reset")
    fresh = AnalyticsOut.model_validate(client.get(f"/api/accounts/{acc['id']}/analytics").json())
    assert fresh.trades == 0 and fresh.net_pnl.status == "insufficient_data"  # since the reset
    allowed = WHITELIST | {  # D-024 chart series + configuration
        "AnalyticsOut.start_balance",
        "AnalyticsOut.trades",
        "GroupOut.trades",
        "EquityPointOut.time",
        "EquityPointOut.balance",
        "EquityPointOut.drawdown_pct",
        "DayOut.net_pnl",
        "DayOut.trades",
    }
    for m in (AnalyticsOut, CostsOut, DayOut, EquityPointOut, GroupOut):
        assert [x for x in numeric_violations(m) if x not in allowed] == [], m.__name__


def test_account_equity_follows_session_order(client: TestClient) -> None:
    from quorum.engine.analytics import AnalyticsOut

    acc = account(client)
    balances = []
    for side in ("buy", "sell"):  # both sessions replay the same day
        v = post(
            client, "/api/sim", {"seed": 1, "data_origin": "synthetic", "account_id": acc["id"]}
        )
        post(client, f"/api/sim/{v.run_id}/order", {"side": side, "notional": 20_000})
        post(client, f"/api/sim/{v.run_id}/advance", {"bars": 30})
        post(client, f"/api/sim/{v.run_id}/close", {"pct": 100})
        post(client, f"/api/sim/{v.run_id}/end")
        balances.append(client.get(f"/api/accounts/{acc['id']}").json()["balance"])
    a = AnalyticsOut.model_validate(client.get(f"/api/accounts/{acc['id']}/analytics").json())
    assert [round(p.balance, 6) for p in a.equity] == [round(b, 6) for b in balances]  # ledger path
