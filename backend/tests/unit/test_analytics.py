"""STE-3 analytics (D-034) on four hand-built trades; expected values worked by hand.

Start 1,000. Net results in close order: +100, -50, -30, +80 (fees 2 each, funding +1 on the first).
Equity 1,100, 1,050, 1,020, 1,100; peak 1,100 throughout after the first trade, so drawdown
0%, 4.545%, 7.273%, 0% -> max 7.273%. Two UTC days: day 1 = +100 - 50 = +50, day 2 = -30 + 80 = +50.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from quorum.engine.analytics import analytics
from quorum.schemas.canonical import AccountInfo, CanonicalSession, CanonicalTrade, SourceInfo

T0 = datetime(2024, 3, 11, 10, tzinfo=UTC)


def tr(i: int, side: str, net: float, hours: float, funding: float | None = None) -> CanonicalTrade:
    entry = 100.0
    s = 1 if side == "long" else -1
    exit_ = entry + s * (net + 2 - (funding or 0)) / 10  # gross / qty
    return CanonicalTrade(
        trade_id=f"t{i}",
        origin="simulated",
        symbol="BTCUSDT",
        side=side,  # type: ignore[arg-type]
        opened_at=T0 + timedelta(hours=hours - 1),
        closed_at=T0 + timedelta(hours=hours),
        entry_price=entry,
        exit_price=exit_,
        quantity=10,
        notional=1000,
        fees=2.0,
        funding=funding,
        realized_pnl=net,
        pnl_source="reported",
        outcome="win" if net > 0 else "loss",
        exit_reason="target" if net > 0 else "stop",
        field_provenance={"opened_at": "reported", "closed_at": "reported"},
    )


def session() -> CanonicalSession:
    trades = [
        tr(1, "long", 100, 1, funding=1.0),
        tr(2, "short", -50, 2),
        tr(3, "long", -30, 25),
        tr(4, "short", 80, 26),
    ]
    return CanonicalSession(
        session_id="a",
        mode="simulation",
        source=SourceInfo(kind="sim", sha256="x"),
        account=AccountInfo(starting_balance=1000, balance_provenance="reported"),
        capabilities={"trades", "equity", "fees"},
        trades=trades,
        data_origin="synthetic",
        created_at=T0,
    )


def test_equity_drawdown_and_returns() -> None:
    a = analytics(session(), slippage_cost=1.5)
    assert [p.balance for p in a.equity] == [1100, 1050, 1020, 1100]
    assert [round(p.drawdown_pct, 3) for p in a.equity] == [0, 4.545, 7.273, 0]
    assert a.max_drawdown_pct.value == pytest.approx(7.2727, abs=1e-3)
    assert a.max_drawdown_pct.evidence_refs == ["t3"]
    assert a.net_pnl.value == pytest.approx(100) and a.return_pct.value == pytest.approx(10)


def test_daily_pnl_by_utc_close_day() -> None:
    a = analytics(session())
    assert [(d.day, d.net_pnl, d.trades) for d in a.daily] == [
        ("2024-03-11", 50, 2),
        ("2024-03-12", 50, 2),
    ]


def test_breakdowns_and_costs() -> None:
    a = analytics(session(), slippage_cost=1.5)
    side = {g.key: g for g in a.groups if g.by == "side"}
    assert (side["long"].trades, side["long"].net_pnl.value) == (2, 70)
    assert (side["short"].trades, side["short"].net_pnl.value) == (2, 30)
    assert side["long"].win_rate.measured.status == "insufficient_data"  # 2 trades < report minimum
    exits = {g.key: g.trades for g in a.groups if g.by == "exit_reason"}
    assert exits == {"stop": 2, "target": 2}
    c = a.costs
    assert (c.fees.value, c.funding.value, c.slippage.value) == (8, 1, 1.5)
    assert c.gross_pnl.value == pytest.approx(100 + 8 - 1)  # net + fees - funding received


def test_hidden_dates_shift_series_and_journals_without_slippage() -> None:
    week = timedelta(weeks=1000)
    a = analytics(session(), shift=lambda t: t - week)
    assert a.daily[0].day.startswith("2005")  # 1,000 weeks earlier, same weekday
    assert a.costs.slippage.status == "not_computable"
