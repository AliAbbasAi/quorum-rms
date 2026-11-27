"""Import hardening (D-035, docs/research/CSV_AUDIT.md): formats real exports use."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from quorum.ingestion.errors import IngestError
from quorum.ingestion.ingest import ingest_bytes, read_table
from quorum.ingestion.mapping import ColumnMapping
from quorum.ingestion.parse import detect_date_order, detect_decimal, parse_datetime, parse_number

M = {
    "symbol": "symbol",
    "side": "side",
    "opened_at": "open",
    "closed_at": "close",
    "entry_price": "entry",
    "exit_price": "exit",
    "quantity": "qty",
    "realized_pnl": "pnl",
}
H = "Symbol,Side,Open,Close,Entry,Exit,Qty,PnL\n"
ROW = "BTCUSDT,Buy,2024-03-01 10:00,2024-03-01 11:00,100,101,1,1\n"


def ingest(text: str, enc: str = "utf-8", **mapping: object):  # type: ignore[no-untyped-def]
    return ingest_bytes(
        text.encode(enc), filename="x.csv", mapping=ColumnMapping(columns=M, **mapping)
    )


@pytest.mark.parametrize(
    ("raw", "decimal", "value"),
    [
        ("1,234.5", "point", 1234.5),
        ("1.234,5", "comma", 1234.5),
        ("$1,000", "point", 1000.0),
        ("-$12.30", "point", -12.3),
        ("(12.30)", "point", -12.3),
        ("12.3 USDT", "point", 12.3),
        ("−12", "point", -12.0),
        ("1 234,5", "comma", 1234.5),
        ("€ 99", "point", 99.0),
    ],
)
def test_parse_number_formats(raw: str, decimal: str, value: float) -> None:
    assert parse_number(raw, decimal) == pytest.approx(value)  # type: ignore[arg-type]


def test_percent_is_never_an_amount() -> None:
    with pytest.raises(ValueError, match="percentage"):
        parse_number("1.5%")


def test_detect_decimal() -> None:
    assert detect_decimal(["100,5", "1,0", "12"]) == "comma"
    assert detect_decimal(["100.5", "1,234.56"]) == "point"
    assert detect_decimal(["1,234", "12"]) == "ambiguous"  # 3-digit groups decide nothing
    assert detect_decimal(["12", "7"]) == "point"  # no separators: nothing to misread
    assert detect_decimal(["100,5", "100.5"]) == "conflict"
    # three decimals are not thousand groups (real workbook: qty 0.077, price 81.596)
    assert detect_decimal(["0.077", "81.596", "107.34"]) == "point"
    assert detect_decimal(["81.596"]) == "ambiguous"
    assert detect_decimal(["0,077", "81,596"]) == "comma"
    assert detect_decimal(["1.234.567", "12,5"]) == "comma"


def test_detect_date_order_and_parse() -> None:
    assert detect_date_order(["13/03/2024 10:00", "01/03/2024"]) == "dmy"
    assert detect_date_order(["03/13/2024"]) == "mdy"
    assert detect_date_order(["03/04/2024"]) == "ambiguous"
    assert detect_date_order(["2024-03-01 10:00", "1709287200000"]) == "ymd"
    assert detect_date_order(["13/03/2024", "03/13/2024"]) == "conflict"
    d = parse_datetime("03/04/24 10:30", None, UTC, "dmy")
    assert d == datetime(2024, 4, 3, 10, 30, tzinfo=UTC)
    with pytest.raises(ValueError, match="day/month order unknown"):
        parse_datetime("03/04/2024", None, UTC, "ymd")


def test_decimal_comma_file_is_not_ten_times_too_big() -> None:
    text = H.replace(",", ";")
    text += "BTCUSDT;Buy;2024-03-01 10:00;2024-03-01 11:00;100,5;101,5;1;1,0\n"
    t = ingest(text).session.trades[0]
    assert (t.entry_price, t.exit_price, t.realized_pnl) == (100.5, 101.5, 1.0)


def test_mixed_number_styles_are_refused_not_guessed() -> None:
    rows = "BTCUSDT,Buy,2024-03-01 10:00,2024-03-01 11:00,100.5,101.5,1,1\n"
    rows += 'ETHUSDT,Buy,2024-03-01 12:00,2024-03-01 13:00,"100,5","101,5",1,1\n'
    with pytest.raises(IngestError, match="choose the number format"):
        ingest(H + rows)
    t = ingest(H + rows.split("\n")[1] + "\n", decimal="comma").session.trades[0]
    assert t.entry_price == 100.5  # the user's choice wins


def test_ambiguous_dates_are_refused_until_chosen() -> None:
    text = H + "BTCUSDT,Buy,03/04/2024 10:00,03/04/2024 11:00,100,101,1,1\n"
    with pytest.raises(IngestError, match="choose the date order"):
        ingest(text)
    t = ingest(text, date_order="mdy").session.trades[0]
    assert t.closed_at.month == 3 and t.closed_at.day == 4


def test_reported_pnl_in_brackets_is_kept() -> None:
    t = ingest(H + "BTCUSDT,Sell,2024-03-01 10:00,2024-03-01 11:00,100,101,1,(1.50)\n")
    assert t.session.trades[0].realized_pnl == -1.5  # from the file, not recomputed


def test_title_lines_blank_and_total_rows_and_utf16() -> None:
    text = "Trade History Report\nAccount: 12345\n\n" + H + ROW + ",,,,,,,\n\nTotal,,,,,,,1\n"
    h, _ = read_table(text.encode(), "x.csv")
    assert h[:2] == ["symbol", "side"]
    r = ingest(text)
    assert (r.n_rows, r.n_valid_rows, len(r.errors)) == (1, 1, 0)
    assert any("total / summary rows skipped" in w for w in r.warnings)
    assert len(ingest(H + ROW, enc="utf-16").session.trades) == 1


def test_symbols_that_start_with_sum_are_not_summary_rows() -> None:
    r = ingest(H + ROW.replace("BTCUSDT", "SUMOUSDT"))
    assert r.session.trades[0].symbol == "SUMOUSDT"
