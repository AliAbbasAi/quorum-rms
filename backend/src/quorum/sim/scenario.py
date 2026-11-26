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
    # Backtesting mode (D-031): hidden context on a coarser timeframe, chart history, date display
    context_interval: str | None = None  # None = same as `interval`
    history_days: int = 0  # chart history before the replay start (not part of the engine bars)
    dates_hidden: bool = True

    @property
    def ctx_scale(self) -> int:
        """Base bars per context bar (15 for 1m replay with 15m context)."""
        if self.context_interval is None:
            return 1
        return INTERVAL_MS[self.context_interval] // INTERVAL_MS[self.interval]

    @property
    def replay_start_ms(self) -> int:
        """Open time of the first candle revealed by the replay."""
        return self.start_ms + self.warmup_bars * INTERVAL_MS[self.interval]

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
    scale: int = 1  # base bars per context bar: "N bars" thresholds mean N context bars

    def move_atr(self, close: F64, i: int, bars_back: int) -> float | None:
        """Signed move over the last `bars_back` context bars, in ATR at bar i."""
        back = bars_back * self.scale
        if i - back < 0 or not np.isfinite(self.atr[i]) or self.atr[i] <= 0:
            return None
        return float((close[i] - close[i - back]) / self.atr[i])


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


def build_context_for(spec: ScenarioSpec, bars: Bars) -> MarketContext:
    """Context on the spec's context timeframe, mapped to every base bar (D-031): each minute
    sees the context of the last 15-minute candle already closed, so D-028 thresholds keep
    their meaning on a 1-minute clock."""
    if spec.ctx_scale == 1:
        return build_context(bars)
    from quorum.market.timeframes import aggregate, completed_index

    assert spec.context_interval is not None
    coarse = aggregate(bars, spec.context_interval)
    full = coarse.close_time - coarse.open_time + 1 == INTERVAL_MS[spec.context_interval]
    coarse = coarse.slice(0, int(np.flatnonzero(full)[-1]) + 1) if full.any() else coarse
    c = build_context(coarse)
    j = completed_index(bars.close_time, coarse.close_time)
    ok = j >= 0
    jj = np.where(ok, j, 0)

    def expand(a: F64) -> F64:
        return np.where(ok, a[jj], np.nan)

    return MarketContext(
        atr=expand(c.atr),
        setup_quality=expand(c.setup_quality),
        trend=np.where(ok, c.trend[jj], 0.0),
        vol_regime=[c.vol_regime[k] if o else "normal" for k, o in zip(jj, ok, strict=True)],
        scale=spec.ctx_scale,
    )


def backtest_spec(
    seed: int,
    symbol: str | None = None,
    start_ms: int | None = None,
    window_days: int = rules.BT_WINDOW_DAYS,
    dates_hidden: bool = False,
) -> ScenarioSpec:
    """Backtesting scenario (D-031): a 1-minute replay from `start_ms` (or a seeded random start),
    with `BT_WARMUP_DAYS` of engine warm-up before it and chart history further back."""
    rng = np.random.default_rng(seed)
    sym = symbol or str(rng.choice(list(rules.SIM_SYMBOLS)))
    q = INTERVAL_MS["15m"]
    day = INTERVAL_MS["1d"]
    if start_ms is None:
        lo, hi = _iso_ms(rules.SIM_WINDOW_FROM), _iso_ms(rules.SIM_WINDOW_TO)
        start_ms = int(rng.integers(lo // q, hi // q)) * q
    start_ms = (start_ms // q) * q  # 15-minute aligned: equity marks are stored per 15 minutes
    engine_start = (start_ms // day) * day - rules.BT_WARMUP_DAYS * day  # midnight UTC
    minutes = INTERVAL_MS["1m"]
    stamp = datetime.fromtimestamp(start_ms / 1000, tz=UTC).strftime("%Y%m%d-%H%M")
    return ScenarioSpec(
        scenario_id=f"{sym}-{stamp}-bt-s{seed}",
        symbol=sym,
        interval="1m",
        start_ms=engine_start,
        warmup_bars=(start_ms - engine_start) // minutes,  # last visible candle ends at start
        dp_every=rules.BT_OBS_MINUTES,
        n_dps=window_days * 24 * 60 // rules.BT_OBS_MINUTES,
        post_bars=rules.SIM_RECOVERY_BARS * 15,
        seed=seed,
        context_interval="15m",
        history_days=rules.BT_HISTORY_DAYS,
        dates_hidden=dates_hidden,
    )
