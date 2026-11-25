"""Fallback preset: canonical column names (and a few common synonyms)."""

from __future__ import annotations

from quorum.ingestion.mapping import ALL_FIELDS, REQUIRED_FIELDS
from quorum.ingestion.presets.base import RoundTripPreset

_SYNONYMS: dict[str, tuple[str, ...]] = {
    "opened_at": ("open_time", "entry_time", "open time", "entry time"),
    "closed_at": ("close_time", "exit_time", "close time", "exit time"),
    "entry_price": ("entry", "open_price", "open price", "entry price"),
    "exit_price": ("exit", "close_price", "close price", "exit price"),
    "quantity": ("qty", "size", "amount"),
    "realized_pnl": ("pnl", "net_pnl", "profit"),
    "fees": ("fee", "commission"),
    "stop_price": ("stop", "stop_loss", "sl"),
    "target_price": ("target", "take_profit", "tp"),
    "setup_tag": ("setup", "tag", "strategy"),
}

PRESET = RoundTripPreset(
    id="generic_roundtrip",
    aliases={f: (f, *_SYNONYMS.get(f, ())) for f in ALL_FIELDS},
    detect_fields=frozenset(REQUIRED_FIELDS),
    instrument_type="other",
)
