"""Binance USD-M funding-rate history (public, no key), cached per complete month as JSON (D-032).

Funding times are normalised to the start of their minute so they line up with 1-minute candles
(Binance stamps them a few milliseconds after the hour).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path

import httpx

from quorum.market.binance import _get
from quorum.market.cache import CACHE_DIR, _month_bounds, _months

URL = "https://fapi.binance.com/fapi/v1/fundingRate"
LIMIT = 1000
MIN = 60_000
Fetcher = Callable[[str, int, int], dict[int, float]]


def fetch_funding(
    symbol: str, start_ms: int, end_ms: int, client: httpx.Client | None = None
) -> dict[int, float]:
    """Funding rates with fundingTime in [start_ms, end_ms), keyed by minute open time."""
    own = client is None
    c = client or httpx.Client(timeout=20.0)
    out: dict[int, float] = {}
    cursor = start_ms
    try:
        while cursor < end_ms:
            r = _get(
                c,
                URL,
                {"symbol": symbol, "startTime": cursor, "endTime": end_ms - 1, "limit": LIMIT},
            )
            page = r.json()
            if not page:
                break
            for row in page:
                t = int(row["fundingTime"])
                out[t - t % MIN] = float(row["fundingRate"])
            last = int(page[-1]["fundingTime"])
            if len(page) < LIMIT or last + 1 <= cursor:
                break
            cursor = last + 1
            time.sleep(0.2)
    finally:
        if own:
            c.close()
    return out


def load_funding(
    symbol: str,
    start_ms: int,
    end_ms: int,
    fetcher: Fetcher = fetch_funding,
    cache_dir: Path | None = None,
) -> dict[int, float]:
    root = (cache_dir or CACHE_DIR) / "futures" / symbol / "funding"
    root.mkdir(parents=True, exist_ok=True)
    now_ms = int(time.time() * 1000)
    out: dict[int, float] = {}
    for y, m in _months(start_ms, end_ms):
        ms, me = _month_bounds(y, m)
        f = root / f"{y:04d}-{m:02d}.json"
        if f.exists():
            part = {int(k): v for k, v in json.loads(f.read_text(encoding="utf-8")).items()}
        else:
            part = fetcher(symbol, ms, me)
            if me <= now_ms:  # complete month: cache it
                f.write_text(
                    json.dumps({str(k): v for k, v in sorted(part.items())}), encoding="utf-8"
                )
        out.update({k: v for k, v in part.items() if start_ms <= k < end_ms})
    return out
