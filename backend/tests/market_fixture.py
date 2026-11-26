"""Real public Binance USD-M futures candles for tests (BTCUSDT 15m, 2024-03-11..16, 480 bars)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from quorum.market.bars import Bars
from quorum.market.cache import from_frame

FIXTURE = Path(__file__).parent / "fixtures" / "market" / "BTCUSDT-15m-futures-2024-03-11_16.csv"


def btc_bars() -> Bars:
    return from_frame("BTCUSDT", "15m", pd.read_csv(FIXTURE))


def fake_fetcher(bars: Bars, calls: list[tuple[int, int]] | None = None):  # type: ignore[no-untyped-def]
    """A fetcher that serves from `bars` instead of the network, recording each call."""

    def fetch(symbol: str, interval: str, start_ms: int, end_ms: int, market: str) -> Bars:
        if calls is not None:
            calls.append((start_ms, end_ms))
        return bars.between(start_ms, end_ms)

    return fetch


FIXTURE_1M = Path(__file__).parent / "fixtures" / "market" / "BTCUSDT-1m-futures-2024-03-11_15.csv"


def btc_1m() -> Bars:
    """Real Binance BTCUSDT perpetual 1-minute candles, 2024-03-11 00:00 to 2024-03-15 23:59 UTC."""
    return from_frame("BTCUSDT", "1m", pd.read_csv(FIXTURE_1M))
