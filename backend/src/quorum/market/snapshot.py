"""As-of views and indicators. Nothing here can see a bar that had not closed at `as_of`."""

from __future__ import annotations

import hashlib

import numpy as np

from quorum.market.bars import F64, Bars


def visible(bars: Bars, as_of_ms: int) -> Bars:
    """Only bars with close_time <= as_of (ARCHITECTURE §5 as-of guard)."""
    j = int(np.searchsorted(bars.close_time, as_of_ms, side="right"))
    return bars.slice(0, j)


def snapshot_hash(bars: Bars) -> str:
    h = hashlib.sha256()
    for a in (bars.open_time, bars.open, bars.high, bars.low, bars.close):
        h.update(a.tobytes())
    return h.hexdigest()[:16]


def atr(bars: Bars, n: int = 14) -> F64:
    """Wilder ATR; nan until n true ranges exist. Uses only past and current bars."""
    size = len(bars)
    out = np.full(size, np.nan)
    if size < n + 1:
        return out
    prev_close = np.concatenate([[bars.close[0]], bars.close[:-1]])
    tr = np.maximum(
        bars.high - bars.low,
        np.maximum(np.abs(bars.high - prev_close), np.abs(bars.low - prev_close)),
    )
    out[n] = tr[1 : n + 1].mean()
    for i in range(n + 1, size):
        out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return out


def ema(values: F64, n: int) -> F64:
    out = np.full(values.size, np.nan)
    if values.size < n:
        return out
    k = 2.0 / (n + 1)
    out[n - 1] = values[:n].mean()
    for i in range(n, values.size):
        out[i] = values[i] * k + out[i - 1] * (1 - k)
    return out
