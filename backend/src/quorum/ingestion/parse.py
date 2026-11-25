"""Low-level value parsing for CSV cells. Every function raises ValueError on bad input."""

from __future__ import annotations

import math
import re
from datetime import UTC, datetime, tzinfo
from zoneinfo import ZoneInfo

_NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def norm_header(h: str) -> str:
    return " ".join(h.replace("﻿", "").strip().lower().split())


def parse_number(raw: str) -> float:
    """Parse '1,234.5', '-12.3 USDT', '1e-3'. Rejects empty and non-numeric text."""
    s = raw.strip().replace(",", "").replace("−", "-")
    if not s:
        raise ValueError("empty")
    m = _NUM_RE.match(s)
    if m is None:
        raise ValueError(f"not a number: {raw!r}")
    rest = s[m.end() :].strip()
    if rest and not rest.replace("%", "").isalpha():
        raise ValueError(f"not a number: {raw!r}")
    v = float(m.group())
    if not math.isfinite(v):
        raise ValueError(f"not finite: {raw!r}")
    return v


def get_tz(name: str) -> tzinfo:
    if name.upper() in {"UTC", "Z", "UTC+0", "UTC+00:00"}:
        return UTC
    return ZoneInfo(name)


def parse_datetime(raw: str, fmt: str | None, tz: tzinfo) -> datetime:
    """Parse a timestamp and return it as aware UTC. Naive values are read in `tz`."""
    s = raw.strip()
    if not s:
        raise ValueError("empty")
    if s.isdigit() and len(s) >= 10:  # epoch seconds or milliseconds
        n = int(s)
        dt = datetime.fromtimestamp(n / 1000 if len(s) >= 13 else n, tz=UTC)
        return dt
    if fmt:
        dt = datetime.strptime(s, fmt)
    else:
        try:
            dt = datetime.fromisoformat(s.replace("/", "-"))
        except ValueError as exc:
            raise ValueError(f"unrecognised datetime: {raw!r}") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz)
    return dt.astimezone(UTC)
