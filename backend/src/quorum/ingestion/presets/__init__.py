"""Preset registry. Detection order: specific exports first, generic last."""

from __future__ import annotations

from collections.abc import Sequence

from quorum.ingestion.presets import (
    binance_futures_trade_history,
    bybit_closed_pnl,
    generic_roundtrip,
    mt5_history,
)
from quorum.ingestion.presets.base import RoundTripPreset

ROUNDTRIP_PRESETS: dict[str, RoundTripPreset] = {
    p.id: p for p in (bybit_closed_pnl.PRESET, mt5_history.PRESET, generic_roundtrip.PRESET)
}
FILLS_PRESETS = (binance_futures_trade_history.ID,)
ALL_PRESET_IDS: tuple[str, ...] = (
    binance_futures_trade_history.ID,
    bybit_closed_pnl.PRESET.id,
    mt5_history.PRESET.id,
    generic_roundtrip.PRESET.id,
)


def detect(headers: Sequence[str]) -> str | None:
    if binance_futures_trade_history.matches(headers):
        return binance_futures_trade_history.ID
    for pid in ("bybit_closed_pnl", "mt5_history", "generic_roundtrip"):
        if ROUNDTRIP_PRESETS[pid].matches(headers):
            return pid
    return None
