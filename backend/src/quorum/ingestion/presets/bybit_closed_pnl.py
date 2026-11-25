"""Bybit derivatives "Closed P&L" export (already round-trip).

UNVERIFIED: header aliases are based on known Bybit export layouts and must be
checked against a real export before relying on them. Conventions assumed:
- "Closed P&L" is net of trading fees and funding (pnl reported, net).
- "Closing Direction" / "Side" is the closing order side: Sell closes a long.
- If no opening time column exists, opened_at is set to closed_at and marked
  `missing`; hold-time and re-entry-latency features then return not_computable.
"""

from __future__ import annotations

from collections.abc import Mapping

from quorum.ingestion.mapping import Record
from quorum.ingestion.parse import norm_header, parse_number
from quorum.ingestion.presets.base import RoundTripPreset

_FEE_COLUMNS = ("opening fee", "closing fee", "open fee", "close fee", "trading fee")


def _post(rec: Record, raw: Mapping[str, str]) -> None:
    if "opened_at" not in rec and "closed_at" in rec:
        rec["opened_at"] = rec["closed_at"]
        rec["_missing"] = {"opened_at"}
    if "fees" not in rec:
        total, found = 0.0, False
        for col, val in raw.items():
            if norm_header(col) in _FEE_COLUMNS and val.strip():
                total += abs(parse_number(val))
                found = True
        if found:
            rec["fees"] = total


PRESET = RoundTripPreset(
    id="bybit_closed_pnl",
    aliases={
        "symbol": ("contracts", "symbol", "contract"),
        "side": ("closing direction", "side", "direction", "trade type"),
        "quantity": ("qty", "quantity", "closed qty", "closed size", "size"),
        "entry_price": ("entry price", "avg entry price", "avg. entry price"),
        "exit_price": ("exit price", "avg exit price", "avg. exit price"),
        "realized_pnl": ("closed p&l", "closed pnl", "realized p&l"),
        "opened_at": ("create time", "created time", "open time", "opened time"),
        "closed_at": (
            "trade time(utc+0)",
            "trade time (utc+0)",
            "trade time",
            "close time",
            "closed time",
            "updated time",
        ),
        "leverage": ("leverage",),
    },
    detect_fields=frozenset(
        {"symbol", "side", "quantity", "entry_price", "exit_price", "realized_pnl", "closed_at"}
    ),
    instrument_type="perp",
    side_values={
        "long": ["close long", "sell", "long"],
        "short": ["close short", "buy", "short"],
    },
    allow_missing=frozenset({"opened_at"}),
    warnings=("bybit_closed_pnl preset is unverified against a real export",),
    postprocess=_post,
)
