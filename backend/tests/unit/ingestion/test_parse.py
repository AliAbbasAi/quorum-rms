from __future__ import annotations

from datetime import UTC, datetime

import pytest

from quorum.ingestion.parse import get_tz, norm_header, parse_datetime, parse_number


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("1,234.5", 1234.5), ("-12.3 USDT", -12.3), ("1e-3", 0.001), (" .5 ", 0.5), ("−2", -2)],
)
def test_parse_number_ok(raw: str, expected: float) -> None:
    assert parse_number(raw) == pytest.approx(expected)


@pytest.mark.parametrize("raw", ["", "abc", "12abc3", "nan", "1.2.3x"])
def test_parse_number_rejects(raw: str) -> None:
    with pytest.raises(ValueError):
        parse_number(raw)


def test_parse_datetime_variants() -> None:
    exp = datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
    assert parse_datetime("2026-01-05 10:00:00", None, UTC) == exp
    assert parse_datetime("2026/01/05 10:00:00", None, UTC) == exp
    assert parse_datetime("2026.01.05 10:00:00", "%Y.%m.%d %H:%M:%S", UTC) == exp
    assert parse_datetime(str(int(exp.timestamp() * 1000)), None, UTC) == exp
    assert parse_datetime("2026-01-05T12:00:00+02:00", None, UTC) == exp
    # naive value read in a non-UTC zone
    assert parse_datetime("2026-01-05 12:00:00", None, get_tz("Europe/Athens")) == exp
    with pytest.raises(ValueError):
        parse_datetime("yesterday", None, UTC)


def test_norm_header() -> None:
    assert norm_header("﻿  Realized   Profit ") == "realized profit"
