"""Scenario windows and their hidden market context (D-028).

A scenario is a seeded window of real candles: warm-up history, then N scheduled decision
points every K bars, then post bars that are never shown (used only for post-path features).
Context per bar (setup quality, volatility regime, move in ATR) uses past bars only.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np
from pydantic import BaseModel, ConfigDict

from quorum import rules
from quorum.market.bars import F64, INTERVAL_MS, Bars
from quorum.market.snapshot import atr, ema


class ScenarioSpec(BaseModel):
    """Everything needed to rebuild a scenario deterministically."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    scenario_id: str
    symbol: str
    interval: str = rules.SIM_INTERVAL
    market: str = rules.SIM_MARKET
    start_ms: int  # open time of the first warm-up bar
    warmup_bars: int = rules.SIM_WARMUP_BARS
    dp_every: int = rules.SIM_DP_EVERY
    n_dps: int = rules.SIM_N_DPS
    post_bars: int = rules.SIM_POST_BARS
    seed: int

    @property
    def total_bars(self) -> int:
        return self.warmup_bars + self.n_dps * self.dp_every + self.post_bars

    @property
    def end_ms(self) -> int:
        return self.start_ms + self.total_bars * INTERVAL_MS[self.interval]

    def dp_bar(self, k: int) -> int:
        """Index of the last visible bar at scheduled decision point k (0-based)."""
        return self.warmup_bars - 1 + k * self.dp_every

    @property
    def last_trade_bar(self) -> int:
        """Last bar of the trading window; positions still open are closed here (forced)."""
        return self.dp_bar(self.n_dps - 1) + self.dp_every


def _iso_ms(d: str) -> int:
    return int(datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp() * 1000)


def pick_scenario(
    seed: int, symbol: str | None = None, n_dps: int = rules.SIM_N_DPS
) -> ScenarioSpec:
    """Seeded choice of symbol and start time from the configured history range."""
    rng = np.random.default_rng(seed)
    sym = symbol or str(rng.choice(list(rules.SIM_SYMBOLS)))
    step = INTERVAL_MS[rules.SIM_INTERVAL]
    lo, hi = _iso_ms(rules.SIM_WINDOW_FROM), _iso_ms(rules.SIM_WINDOW_TO)
    start = int(rng.integers(lo // step, hi // step)) * step
    stamp = datetime.fromtimestamp(start / 1000, tz=UTC).strftime("%Y%m%d-%H%M")
    return ScenarioSpec(
        scenario_id=f"{sym}-{stamp}-s{seed}", symbol=sym, start_ms=start, seed=seed, n_dps=n_dps
    )


@dataclass(frozen=True)
class MarketContext:
    """Per-bar context, causal (index i uses bars <= i). Hidden from the client."""

    atr: F64
    setup_quality: F64  # 1.0 / 0.5 / 0.0, nan during indicator warm-up
    trend: F64  # +1 up, -1 down, 0 none
    vol_regime: list[str]  # low / normal / high

    def move_atr(self, close: F64, i: int, bars_back: int) -> float | None:
        """Signed move over the last `bars_back` bars, in ATR at bar i."""
        if i - bars_back < 0 or not np.isfinite(self.atr[i]) or self.atr[i] <= 0:
            return None
        return float((close[i] - close[i - bars_back]) / self.atr[i])


def build_context(bars: Bars) -> MarketContext:
    a = atr(bars, 14)
    fast = ema(bars.close, rules.SIM_SETUP_EMA_FAST)
    slow = ema(bars.close, rules.SIM_SETUP_EMA_SLOW)
    n = len(bars)
    k = rules.SIM_SETUP_SLOPE_BARS
    trend = np.zeros(n)
    quality = np.full(n, np.nan)
    for i in range(n):
        if i < k or not (np.isfinite(slow[i]) and np.isfinite(slow[i - k]) and np.isfinite(a[i])):
            continue
        slope = slow[i] - slow[i - k]
        up = bars.close[i] > slow[i] and slope > 0
        down = bars.close[i] < slow[i] and slope < 0
        trend[i] = 1.0 if up else -1.0 if down else 0.0
        if trend[i] == 0:
            quality[i] = 0.0
            continue
        near = abs(bars.close[i] - fast[i]) <= rules.SIM_SETUP_PULLBACK_ATR * a[i]
        on_side = (bars.close[i] >= slow[i]) if up else (bars.close[i] <= slow[i])
        quality[i] = 1.0 if (near and on_side) else 0.5
    # volatility regime: ATR as % of price vs its own distribution so far (causal tertiles)
    rel = a / bars.close
    regime: list[str] = []
    for i in range(n):
        past = rel[: i + 1][np.isfinite(rel[: i + 1])]
        if past.size < 20 or not np.isfinite(rel[i]):
            regime.append("normal")
            continue
        lo, hi = np.percentile(past, [33.3, 66.7])
        regime.append("low" if rel[i] < lo else "high" if rel[i] > hi else "normal")
    return MarketContext(atr=a, setup_quality=quality, trend=trend, vol_regime=regime)
