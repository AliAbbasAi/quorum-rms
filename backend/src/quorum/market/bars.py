"""OHLCV bars as aligned numpy arrays. Times are epoch milliseconds, UTC."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]

INTERVAL_MS: dict[str, int] = {
    "1m": 60_000,
    "5m": 300_000,
    "15m": 900_000,
    "1h": 3_600_000,
    "4h": 14_400_000,
    "1d": 86_400_000,
}


@dataclass(frozen=True)
class Bars:
    symbol: str
    interval: str
    open_time: I64
    open: F64
    high: F64
    low: F64
    close: F64
    volume: F64
    close_time: I64

    def __len__(self) -> int:
        return int(self.open_time.size)

    def slice(self, start: int, stop: int) -> Bars:
        s = slice(start, stop)
        return Bars(
            self.symbol,
            self.interval,
            self.open_time[s],
            self.open[s],
            self.high[s],
            self.low[s],
            self.close[s],
            self.volume[s],
            self.close_time[s],
        )

    def between(self, start_ms: int, end_ms: int) -> Bars:
        """Bars whose open_time lies in [start_ms, end_ms)."""
        i = int(np.searchsorted(self.open_time, start_ms, side="left"))
        j = int(np.searchsorted(self.open_time, end_ms, side="left"))
        return self.slice(i, j)

    @staticmethod
    def concat(parts: list[Bars]) -> Bars:
        if not parts:
            raise ValueError("no bars to concatenate")
        first = parts[0]
        merged = Bars(
            first.symbol,
            first.interval,
            np.concatenate([p.open_time for p in parts]),
            np.concatenate([p.open for p in parts]),
            np.concatenate([p.high for p in parts]),
            np.concatenate([p.low for p in parts]),
            np.concatenate([p.close for p in parts]),
            np.concatenate([p.volume for p in parts]),
            np.concatenate([p.close_time for p in parts]),
        )
        # de-duplicate on open_time, keep order
        _, idx = np.unique(merged.open_time, return_index=True)
        idx.sort()
        return Bars(
            first.symbol,
            first.interval,
            merged.open_time[idx],
            merged.open[idx],
            merged.high[idx],
            merged.low[idx],
            merged.close[idx],
            merged.volume[idx],
            merged.close_time[idx],
        )

    def validate(self) -> None:
        n = len(self)
        arrays = (self.open, self.high, self.low, self.close, self.volume, self.close_time)
        if any(a.size != n for a in arrays):
            raise ValueError("bar arrays have different lengths")
        if n and np.any(np.diff(self.open_time) <= 0):
            raise ValueError("open_time must be strictly increasing")
        if n and (
            np.any(self.high < np.maximum(self.open, self.close))
            or np.any(self.low > np.minimum(self.open, self.close))
        ):
            raise ValueError("high/low do not bound open/close")
