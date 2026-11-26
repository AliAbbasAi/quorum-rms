"""Binance public klines (no API key). USD-M futures by default (D-028).

Network access lives only here; everything else works on `Bars`.
"""

from __future__ import annotations

import time
from typing import Literal

import httpx
import numpy as np

from quorum.market.bars import INTERVAL_MS, Bars

Market = Literal["futures", "spot"]
ENDPOINTS: dict[str, tuple[str, int]] = {
    "futures": ("https://fapi.binance.com/fapi/v1/klines", 1500),
    "spot": ("https://api.binance.com/api/v3/klines", 1000),
}


def parse_klines(symbol: str, interval: str, rows: list[list[object]]) -> Bars:
    """Binance kline rows -> Bars (fields: open time, o, h, l, c, volume, close time, ...)."""

    def col(i: int, dtype: type) -> np.ndarray:
        return np.asarray([r[i] for r in rows], dtype=dtype)

    return Bars(
        symbol=symbol,
        interval=interval,
        open_time=col(0, np.int64),
        open=col(1, np.float64),
        high=col(2, np.float64),
        low=col(3, np.float64),
        close=col(4, np.float64),
        volume=col(5, np.float64),
        close_time=col(6, np.int64),
    )


RETRY_WAITS = (0.5, 1.0, 2.0, 4.0)  # seconds between attempts


def _get(c: httpx.Client, url: str, params: dict[str, object]) -> httpx.Response:
    """GET with retries on network errors (DNS, connect, timeout) and on 429 / 5xx answers."""
    for wait in (*RETRY_WAITS, None):
        try:
            r = c.get(url, params=params)  # type: ignore[arg-type]
            if r.status_code != 429 and r.status_code < 500:
                r.raise_for_status()
                return r
            err: Exception = httpx.HTTPStatusError(
                f"HTTP {r.status_code}", request=r.request, response=r
            )
        except httpx.TransportError as exc:
            err = exc
        if wait is None:
            raise err
        time.sleep(wait)
    raise AssertionError("unreachable")


def fetch_klines(
    symbol: str,
    interval: str,
    start_ms: int,
    end_ms: int,
    market: Market = "futures",
    client: httpx.Client | None = None,
) -> Bars:
    """All closed bars with open_time in [start_ms, end_ms). Paginates; polite pacing."""
    if interval not in INTERVAL_MS:
        raise ValueError(f"unsupported interval {interval}")
    url, limit = ENDPOINTS[market]
    own = client is None
    c = client or httpx.Client(timeout=20.0)
    rows: list[list[object]] = []
    cursor = start_ms
    try:
        while cursor < end_ms:
            r = _get(
                c,
                url,
                {
                    "symbol": symbol,
                    "interval": interval,
                    "startTime": cursor,
                    "endTime": end_ms - 1,
                    "limit": limit,
                },
            )
            page = r.json()
            if not page:
                break
            rows.extend(page)
            last_open = int(page[-1][0])
            nxt = last_open + INTERVAL_MS[interval]
            if nxt <= cursor:
                break
            cursor = nxt
            if len(page) < limit:
                break
            time.sleep(0.2)
    finally:
        if own:
            c.close()
    now_ms = int(time.time() * 1000)
    closed = [row for row in rows if int(str(row[6])) < now_ms]  # drop the still-forming bar
    bars = parse_klines(symbol, interval, closed)
    bars.validate()
    return bars
