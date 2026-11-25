"""Hand-built exports per preset. Expected values computed by hand in comments."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from quorum.ingestion.errors import IngestError
from quorum.ingestion.ingest import ingest_bytes, ingest_csv
from quorum.ingestion.mapping import ColumnMapping

FIXTURES = Path(__file__).resolve().parents[4] / "data" / "synthetic" / "fixtures"


def csv(text: str) -> bytes:
    return "\n".join(line.strip() for line in text.strip().splitlines()).encode()


# --- Binance futures fills --------------------------------------------------

BINANCE = csv(
    """
    Date(UTC),Symbol,Side,Price,Quantity,Amount,Fee,Realized Profit
    2026-01-05 10:00:00,BTCUSDT,BUY,100,1,100,0.04 USDT,0
    2026-01-05 10:05:00,BTCUSDT,BUY,90,1,90,0.036 USDT,0
    2026-01-05 10:30:00,BTCUSDT,SELL,110,2,220,0.088 USDT,30
    2026-01-05 11:00:00,BTCUSDT,SELL,110,1,110,0.044 USDT,0
    2026-01-05 11:10:00,BTCUSDT,BUY,100,3,300,0.12 USDT,10
    2026-01-05 11:40:00,BTCUSDT,SELL,105,2,210,0.084 USDT,10
    2026-01-05 12:00:00,ETHUSDT,BUY,10,1,10,0.004 USDT,0
    """
)


def test_binance_fills_aggregate_into_round_trips() -> None:
    r = ingest_bytes(BINANCE, now=datetime(2026, 1, 6, tzinfo=UTC))
    assert r.preset == "binance_futures_trade_history"
    t1, t2, t3 = r.session.trades
    # Trip 1: long, buys 1@100 + 1@90 (add underwater), sells 2@110.
    assert (t1.side, t1.quantity) == ("long", 2)
    assert t1.entry_price == pytest.approx(95)
    assert t1.exit_price == pytest.approx(110)
    assert t1.fees == pytest.approx(0.164)
    assert t1.realized_pnl == pytest.approx(30 - 0.164)
    assert (t1.adds_count, t1.adds_underwater) == (1, 1)
    assert t1.field_provenance["entry_price"] == "derived"
    # Trip 2: short 1@110 closed by first third of BUY 3@100 (flip); fee 0.044 + 0.04.
    assert (t2.side, t2.quantity, t2.exit_price) == ("short", 1, 100)
    assert t2.fees == pytest.approx(0.084)
    assert t2.realized_pnl == pytest.approx(10 - 0.084)
    # Trip 3: long 2@100 from the flip remainder (fee 0.08), sold 2@105 (fee 0.084).
    assert (t3.side, t3.quantity, t3.entry_price) == ("long", 2, 100)
    assert t3.opened_at == datetime(2026, 1, 5, 11, 10, tzinfo=UTC)
    assert t3.fees == pytest.approx(0.164)
    # ETH position never closed -> warning, not a trade.
    assert [w.code for w in r.row_warnings] == ["open_position"]
    assert r.session.data_origin == "real"
    assert "fees" in r.session.capabilities


def test_binance_fee_in_other_coin_is_unknown() -> None:
    data = csv(
        """
        Time(UTC),Symbol,Side,Price,Quantity,Fee,Fee Coin,Realized Profit
        2026-01-05 10:00:00,BTCUSDT,BUY,100,1,0.001,BNB,0
        2026-01-05 10:30:00,BTCUSDT,SELL,110,1,0.04,USDT,10
        """
    )
    t = ingest_bytes(data).session.trades[0]
    assert t.fees is None
    assert t.field_provenance["fees"] == "missing"
    assert t.realized_pnl == pytest.approx(10.0)  # derived gross, no fee deducted
    assert t.pnl_source == "derived"


# --- Bybit closed P&L ------------------------------------------------------

BYBIT = csv(
    """
    Contracts,Closing Direction,Qty,Entry Price,Exit Price,Closed P&L,Exit Type,Trade Time(UTC+0)
    BTCUSDT,Close Long,0.5,40000,41000,495.5,Trade,2026-01-05 10:00:00
    ETHUSDT,Sell,2,2000,1990,-24.1,Trade,2026-01-05 12:00:00
    BTCUSDT,Close Short,0.1,41000,40000,99,Trade,2026-01-05 14:00:00
    """
)


def test_bybit_closed_pnl() -> None:
    r = ingest_bytes(BYBIT)
    assert r.preset == "bybit_closed_pnl"
    a, b, c = r.session.trades
    assert (a.side, a.realized_pnl, a.pnl_source, a.outcome) == ("long", 495.5, "reported", "win")
    assert (b.side, b.outcome) == ("long", "loss")
    assert c.side == "short"
    assert a.field_provenance["opened_at"] == "missing"
    assert a.opened_at == a.closed_at
    assert any("opening times" in w for w in r.warnings)


# --- MT5 positions -----------------------------------------------------------

MT5 = csv(
    """
    Time,Position,Symbol,Type,Volume,Price,S / L,T / P,Time,Price,Commission,Swap,Profit
    2026.01.05 10:00:00,1001,BTCUSD,buy,0.1,40000,39600,0,2026.01.05 11:00:00,40400,-2,-0.5,40
    2026.01.05 12:00:00,1002,BTCUSD,sell,0.1,40400,0,0,2026.01.05 12:30:00,40500,-2,0,-10
    """
)


def test_mt5_history() -> None:
    r = ingest_bytes(MT5)
    assert r.preset == "mt5_history"
    a, b = r.session.trades
    assert a.trade_id == "1001"
    assert a.realized_pnl == pytest.approx(40 - 2 - 0.5)
    assert a.fees == pytest.approx(2)
    assert a.stop_price == 39600 and a.target_price is None
    # risk = |40000-39600| * 0.1 = 40 -> R = 37.5/40
    assert a.r_multiple == pytest.approx(37.5 / 40)
    assert b.stop_price is None and b.side == "short" and b.outcome == "loss"
    assert a.instrument_type == "cfd"


# --- generic + validation rules ------------------------------------------------


def test_generic_synthetic_fixture_is_flagged_synthetic() -> None:
    r = ingest_csv(FIXTURES / "clean_n60_s7.csv")
    assert r.preset == "generic_roundtrip"
    assert len(r.session.trades) == 60
    assert r.session.data_origin == "synthetic"


GENERIC_HEAD = "symbol,side,opened_at,closed_at,entry_price,exit_price,quantity"


def _generic(rows: list[str]) -> bytes:
    return "\n".join([GENERIC_HEAD, *rows]).encode()


GOOD = "BTCUSDT,long,2026-01-05 10:{m:02d}:00,2026-01-05 10:{m2:02d}:00,100,101,1"


def test_under_ten_percent_bad_rows_imports_with_errors() -> None:
    rows = [GOOD.format(m=i, m2=i + 1) for i in range(0, 40, 2)]  # 20 good
    rows.append("BTCUSDT,sideways,2026-01-05 11:00:00,2026-01-05 11:01:00,100,101,1")
    r = ingest_bytes(_generic(rows))
    assert len(r.session.trades) == 20
    assert [(e.row, e.code) for e in r.errors] == [(21, "bad_side")]
    assert r.n_valid_rows == 20


def test_over_ten_percent_bad_rows_fails() -> None:
    rows = [GOOD.format(m=i, m2=i + 1) for i in range(0, 10, 2)]  # 5 good
    rows.append("BTCUSDT,long,not-a-date,2026-01-05 11:01:00,100,101,1")
    with pytest.raises(IngestError) as exc:
        ingest_bytes(_generic(rows))
    assert exc.value.errors[0].code == "bad_datetime"


def test_duplicates_rejected() -> None:
    rows = [GOOD.format(m=i, m2=i + 1) for i in range(0, 40, 2)]
    rows.append(rows[0])
    r = ingest_bytes(_generic(rows))
    assert len(r.session.trades) == 20
    assert r.errors[0].code == "duplicate"


def test_closed_before_open_is_invalid() -> None:
    rows = [GOOD.format(m=i, m2=i + 1) for i in range(0, 40, 2)]
    rows.append("BTCUSDT,long,2026-01-05 12:00:00,2026-01-05 11:00:00,100,101,1")
    r = ingest_bytes(_generic(rows))
    assert r.errors[0].code == "invalid_trade"


def test_unknown_format_and_unmapped_fields() -> None:
    with pytest.raises(IngestError, match="could not detect"):
        ingest_bytes(b"a,b,c\n1,2,3\n")
    mapping = ColumnMapping(columns={"symbol": "a", "side": "b"})
    with pytest.raises(IngestError, match="unmapped required fields"):
        ingest_bytes(b"a,b,c\n1,2,3\n", mapping=mapping)


def test_custom_mapping_with_timezone_and_balance() -> None:
    data = (
        b"Ticker,Dir,In,Out,Px In,Px Out,Size\n"
        b"ethusdt,BUY,2026-01-05 12:00,2026-01-05 13:00,10,11,2\n"
    )
    mapping = ColumnMapping(
        columns={
            "symbol": "ticker",
            "side": "dir",
            "opened_at": "in",
            "closed_at": "out",
            "entry_price": "px in",
            "exit_price": "px out",
            "quantity": "size",
        },
        timezone="Asia/Karachi",
        starting_balance=500,
    )
    r = ingest_bytes(data, mapping=mapping)
    t = r.session.trades[0]
    assert t.symbol == "ETHUSDT" and t.side == "long"
    assert t.opened_at == datetime(2026, 1, 5, 7, 0, tzinfo=UTC)  # PKT = UTC+5
    assert t.realized_pnl == pytest.approx(2.0) and t.pnl_source == "derived"
    assert r.session.account.starting_balance == 500
    assert "equity" in r.session.capabilities
