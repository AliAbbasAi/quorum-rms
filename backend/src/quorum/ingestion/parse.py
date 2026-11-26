"""Low-level value parsing for CSV cells. Every function raises ValueError on bad input."""

from __future__ import annotations

import math
import re
from datetime import UTC, datetime, tzinfo
from typing import Literal
from zoneinfo import ZoneInfo

_NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def norm_header(h: str) -> str:
    return " ".join(h.replace("﻿", "").strip().lower().split())


_CURRENCY_RE = re.compile(r"^(?:US\$|\$|€|£)\s*|\s*(?:USDT|USDC|USD|EUR|GBP|\$|€|£)$", re.I)
# Evidence of a decimal mark. One separator followed by exactly three digits ('1,234', '81.596')
# is ambiguous and is no evidence, unless the integer part is 0 or has 4+ digits (no thousand
# group looks like that) or the number carries two groups or both marks.
_COMMA_DECIMAL_RE = re.compile(
    r"^[-+]?\d+,(?:\d{1,2}|\d{4,})$|^[-+]?(?:0|\d{4,}),\d+$"
    r"|^[-+]?\d{1,3}(?:\.\d{3})+,\d+$|^[-+]?\d{1,3}(?:\.\d{3}){2,}$"
)
_POINT_DECIMAL_RE = re.compile(
    r"^[-+]?\d+\.(?:\d{1,2}|\d{4,})$|^[-+]?(?:0|\d{4,})\.\d+$"
    r"|^[-+]?\d{1,3}(?:,\d{3})+\.\d+$|^[-+]?\d{1,3}(?:,\d{3}){2,}$"
)
Decimal = Literal["point", "comma"]


def _clean(raw: str) -> tuple[str, bool]:
    """Strip spaces, currency symbols and accounting brackets; returns (text, negative)."""
    s = raw.strip().replace("\u2212", "-").replace("\u00a0", "").replace("\u202f", "")
    neg = False
    if s.startswith("(") and s.endswith(")"):  # accounting negative: (1.00)
        s, neg = s[1:-1].strip(), True
    s = _CURRENCY_RE.sub("", s).strip()
    if s.startswith("-$") or s.startswith("-€") or s.startswith("-£"):
        s = "-" + s[2:]
    return s.replace(" ", ""), neg


def parse_number(raw: str, decimal: Decimal = "point") -> float:
    """Parse '1,234.5', '1.234,5' (decimal="comma"), '$1,000', '(12.30)', '-12.3 USDT', '1e-3'.

    Refuses empty text, percentages (a % is never a price, size or money amount) and other text.
    """
    s, neg = _clean(raw)
    if not s:
        raise ValueError("empty")
    if "%" in s:
        raise ValueError(f"looks like a percentage, not an amount: {raw!r}")
    s = s.replace(".", "").replace(",", ".") if decimal == "comma" else s.replace(",", "")
    m = _NUM_RE.match(s)
    if m is None:
        raise ValueError(f"not a number: {raw!r}")
    rest = s[m.end() :].strip()
    if rest and not rest.isalpha():
        raise ValueError(f"not a number: {raw!r}")
    v = float(m.group())
    if not math.isfinite(v):
        raise ValueError(f"not finite: {raw!r}")
    return -abs(v) if neg else v


_AMBIGUOUS_NUM_RE = re.compile(r"^[-+]?\d{1,3}[.,]\d{3}$")


def detect_decimal(values: list[str]) -> Literal["point", "comma", "ambiguous", "conflict"]:
    """Which decimal mark a file uses, from its number cells. '1,234' / '81.596' are no evidence
    either way; a file with only such cells is 'ambiguous' (the user chooses), and a file with
    no separators at all is 'point' (nothing to misread)."""
    comma = point = ambiguous = 0
    for raw in values:
        s, _ = _clean(raw)
        if _COMMA_DECIMAL_RE.match(s):
            comma += 1
        elif _POINT_DECIMAL_RE.match(s):
            point += 1
        elif _AMBIGUOUS_NUM_RE.match(s):
            ambiguous += 1
    if comma and point:
        return "conflict"
    if comma or point:
        return "comma" if comma else "point"
    return "ambiguous" if ambiguous else "point"


_DMY_RE = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})(?:[ T](.+))?$")
DateOrder = Literal["ymd", "dmy", "mdy"]


def detect_date_order(values: list[str]) -> Literal["ymd", "dmy", "mdy", "ambiguous", "conflict"]:
    """For dates like 03/04/2024: a first part above 12 means day-first, a second part above 12
    means month-first. Files with none of these dates are 'ymd' (ISO and epoch need no order)."""
    dm = md = seen = 0
    for raw in values:
        m = _DMY_RE.match(raw.strip())
        if not m:
            continue
        seen += 1
        a, b = int(m.group(1)), int(m.group(2))
        dm += a > 12
        md += b > 12
    if dm and md:
        return "conflict"
    if dm:
        return "dmy"
    if md:
        return "mdy"
    return "ambiguous" if seen else "ymd"


def get_tz(name: str) -> tzinfo:
    if name.upper() in {"UTC", "Z", "UTC+0", "UTC+00:00"}:
        return UTC
    return ZoneInfo(name)


def parse_datetime(raw: str, fmt: str | None, tz: tzinfo, order: DateOrder = "ymd") -> datetime:
    """Parse a timestamp and return it as aware UTC. Naive values are read in `tz`.
    `order` resolves dates written as 03/04/2024 (day-first 'dmy' or month-first 'mdy')."""
    s = raw.strip()
    if not s:
        raise ValueError("empty")
    if s.isdigit() and len(s) >= 10:  # epoch seconds or milliseconds
        n = int(s)
        dt = datetime.fromtimestamp(n / 1000 if len(s) >= 13 else n, tz=UTC)
        return dt
    m = _DMY_RE.match(s)
    if fmt:
        dt = datetime.strptime(s, fmt)
    elif m and order in ("dmy", "mdy"):
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        day, month = (a, b) if order == "dmy" else (b, a)
        year = y + 2000 if y < 100 else y
        rest = (m.group(4) or "00:00").strip()
        try:
            t = datetime.fromisoformat(f"2000-01-01T{rest}")
        except ValueError as exc:
            raise ValueError(f"unrecognised time: {raw!r}") from exc
        dt = datetime(year, month, day, t.hour, t.minute, t.second, t.microsecond, tzinfo=t.tzinfo)
    elif m:
        raise ValueError(f"day/month order unknown for {raw!r}: choose the date order")
    else:
        try:
            dt = datetime.fromisoformat(s.replace("/", "-"))
        except ValueError as exc:
            raise ValueError(f"unrecognised datetime: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(UTC)
