"""Build higher timeframes from 1-minute candles (SIM_SPEC_V2 §3, D-031).

Buckets are UTC-aligned (open_time // tf_ms), which is Binance's convention: 4h candles open at
00/04/08/... UTC and 1D candles at 00:00 UTC. The last bucket may be partial: it holds only the
minutes given, which is how a replay shows the candle still forming.
"""

from __future__ import annotations

import numpy as np

from quorum.market.bars import INTERVAL_MS, Bars

TIMEFRAMES = ("1m", "5m", "15m", "1h", "4h", "1d")


def tf_ms(tf: str) -> int:
    if tf not in INTERVAL_MS:
        raise ValueError(f"unknown timeframe {tf!r}")
    return INTERVAL_MS[tf]


def aggregate(bars: Bars, tf: str) -> Bars:
    """Aggregate bars (of any smaller interval) into `tf` candles; the last one may be partial."""
    step = tf_ms(tf)
    if len(bars) == 0 or step == INTERVAL_MS.get(bars.interval, -1):
        return bars
    keys = bars.open_time // step
    starts = np.flatnonzero(np.r_[True, keys[1:] != keys[:-1]])
    ends = np.r_[starts[1:], len(bars)] - 1
    return Bars(
        bars.symbol,
        tf,
        (keys[starts] * step).astype(np.int64),
        bars.open[starts],
        np.maximum.reduceat(bars.high, starts),
        np.minimum.reduceat(bars.low, starts),
        bars.close[ends],
        np.add.reduceat(bars.volume, starts),
        bars.close_time[ends],
    )


def completed_index(base_close_time: np.ndarray, coarse_close_time: np.ndarray) -> np.ndarray:
    """For each base bar, the index of the last coarse bar already completed at its close
    (-1 if none). Coarse bars must be complete buckets (close_time = bucket end)."""
    return np.searchsorted(coarse_close_time, base_close_time, side="right") - 1
