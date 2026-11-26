"""Monthly parquet cache under data/market/ (gitignored) with a SHA-256 manifest.

Only complete months are cached; the current month is always fetched fresh.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from quorum.market.bars import Bars
from quorum.market.binance import Market, fetch_klines

REPO_ROOT = Path(__file__).resolve().parents[4]
CACHE_DIR = REPO_ROOT / "data" / "market"

Fetcher = Callable[[str, str, int, int, Market], Bars]


def _month_bounds(year: int, month: int) -> tuple[int, int]:
    start = datetime(year, month, 1, tzinfo=UTC)
    end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=UTC)
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000)


def _months(start_ms: int, end_ms: int) -> list[tuple[int, int]]:
    d = datetime.fromtimestamp(start_ms / 1000, tz=UTC)
    y, m = d.year, d.month
    out = []
    while True:
        s, _ = _month_bounds(y, m)
        if s >= end_ms:
            break
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def to_frame(b: Bars) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "open_time": b.open_time,
            "open": b.open,
            "high": b.high,
            "low": b.low,
            "close": b.close,
            "volume": b.volume,
            "close_time": b.close_time,
        }
    )


def from_frame(symbol: str, interval: str, df: pd.DataFrame) -> Bars:
    return Bars(
        symbol,
        interval,
        df["open_time"].to_numpy(np.int64),
        df["open"].to_numpy(np.float64),
        df["high"].to_numpy(np.float64),
        df["low"].to_numpy(np.float64),
        df["close"].to_numpy(np.float64),
        df["volume"].to_numpy(np.float64),
        df["close_time"].to_numpy(np.int64),
    )


def _record(manifest: Path, key: str, path: Path) -> None:
    data = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    data[key] = {
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "rows": int(pd.read_parquet(path).shape[0]),
    }
    manifest.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")


def load_bars(
    symbol: str,
    interval: str,
    start_ms: int,
    end_ms: int,
    market: Market = "futures",
    fetcher: Fetcher = fetch_klines,
    cache_dir: Path | None = None,
) -> Bars:
    """Bars with open_time in [start_ms, end_ms), filled from cache or Binance."""
    root = (cache_dir or CACHE_DIR) / market / symbol / interval
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "manifest.json"
    now_ms = int(time.time() * 1000)
    parts: list[Bars] = []
    for y, m in _months(start_ms, end_ms):
        ms, me = _month_bounds(y, m)
        path = root / f"{y:04d}-{m:02d}.parquet"
        if path.exists():
            parts.append(from_frame(symbol, interval, pd.read_parquet(path)))
            continue
        b = fetcher(symbol, interval, ms, min(me, now_ms), market)
        if me <= now_ms and len(b):  # complete month: cache it
            to_frame(b).to_parquet(path, index=False)
            _record(manifest, path.name, path)
        parts.append(b)
    bars = Bars.concat(parts).between(start_ms, end_ms)
    bars.validate()
    return bars
