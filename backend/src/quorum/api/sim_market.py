"""Where the simulator gets candles: Binance (cached) in the app, saved files offline (e2e, tests).

A market provides three things: the engine's candles for a scenario, the scenario itself (guided
window or backtest start point, D-028 / D-031), and chart history before the replay start.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Protocol

import pandas as pd

from quorum import rules
from quorum.market.bars import INTERVAL_MS, Bars
from quorum.market.cache import from_frame, load_bars
from quorum.market.funding import load_funding
from quorum.market.timeframes import aggregate
from quorum.sim.scenario import ScenarioSpec, backtest_spec, pick_scenario

Mode = Literal["free", "guided"]
DAY = INTERVAL_MS["1d"]


class SimMarket(Protocol):
    def bars(self, spec: ScenarioSpec) -> Bars: ...

    def pick(
        self,
        seed: int,
        mode: Mode,
        symbol: str | None,
        start_ms: int | None,
        window_days: int,
        dates_hidden: bool,
    ) -> ScenarioSpec: ...

    def history(self, symbol: str, tf: str, from_ms: int, to_ms: int) -> Bars: ...

    def funding(self, symbol: str, from_ms: int, to_ms: int) -> dict[int, float]: ...


class BinanceMarket:
    """Public Binance USD-M candles through the monthly parquet cache."""

    def bars(self, spec: ScenarioSpec) -> Bars:
        return load_bars(spec.symbol, spec.interval, spec.start_ms, spec.end_ms, market="futures")

    def pick(
        self,
        seed: int,
        mode: Mode,
        symbol: str | None,
        start_ms: int | None,
        window_days: int,
        dates_hidden: bool,
    ) -> ScenarioSpec:
        if mode == "guided":
            return pick_scenario(seed, symbol, rules.SIM_N_DPS)
        return backtest_spec(seed, symbol, start_ms, window_days, dates_hidden)

    def history(self, symbol: str, tf: str, from_ms: int, to_ms: int) -> Bars:
        # native Binance candles of that timeframe (equal to 1m aggregation, SIM_SPEC_V2 B14)
        return load_bars(symbol, tf, from_ms, to_ms, market="futures")

    def funding(self, symbol: str, from_ms: int, to_ms: int) -> dict[int, float]:
        return load_funding(symbol, from_ms, to_ms)


class FileMarket:
    """Saved candle files (`SYMBOL-INTERVAL-...csv`), e.g. the test fixtures. Guided mode uses the
    15m file from its first bar; backtests use the 1m file, starting after the engine warm-up."""

    def __init__(self, paths: list[str], funding: dict[int, float] | None = None) -> None:
        self.rates = funding or {}  # no funding file offline unless a test supplies rates
        self.files: dict[str, Bars] = {}
        for p in paths:
            symbol, interval = Path(p).stem.split("-")[:2]
            self.files[interval] = from_frame(symbol, interval, pd.read_csv(p))

    def _file(self, interval: str) -> Bars:
        if interval not in self.files:
            raise OSError(f"no {interval} candle file configured")
        return self.files[interval]

    def bars(self, spec: ScenarioSpec) -> Bars:
        return self._file(spec.interval).between(spec.start_ms, spec.end_ms)

    def pick(
        self,
        seed: int,
        mode: Mode,
        symbol: str | None,
        start_ms: int | None,
        window_days: int,
        dates_hidden: bool,
    ) -> ScenarioSpec:
        if mode == "guided":
            b = self._file("15m")
            fits = (len(b) - rules.SIM_WARMUP_BARS - rules.SIM_POST_BARS) // rules.SIM_DP_EVERY
            return ScenarioSpec(
                scenario_id=f"{b.symbol}-file-s{seed}",
                symbol=b.symbol,
                start_ms=int(b.open_time[0]),
                seed=seed,
                n_dps=min(rules.SIM_N_DPS, fits),  # a short file gives a shorter session
            )
        b = self._file("1m")
        first = (int(b.open_time[0]) // DAY) * DAY
        earliest = first + rules.BT_WARMUP_DAYS * DAY
        start = earliest if start_ms is None or start_ms < earliest else start_ms
        left = (int(b.close_time[-1]) + 1 - start) // 60_000 - rules.SIM_RECOVERY_BARS * 15
        days = max(1, min(window_days, left // 1440))
        return backtest_spec(seed, b.symbol, start, days, dates_hidden)

    def history(self, symbol: str, tf: str, from_ms: int, to_ms: int) -> Bars:
        return aggregate(self._file("1m"), tf).between(from_ms, to_ms)

    def funding(self, symbol: str, from_ms: int, to_ms: int) -> dict[int, float]:
        return {k: v for k, v in self.rates.items() if from_ms <= k < to_ms}
