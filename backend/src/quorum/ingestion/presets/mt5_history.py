"""MetaTrader 5 history, "Positions" table exported to CSV.

UNVERIFIED: layout assumed to be
  Time, Position, Symbol, Type, Volume, Price, S / L, T / P, Time, Price,
  Commission, Swap, Profit
(the duplicate Time/Price headers become "time.1"/"price.1" on read).
Conventions assumed:
- Times are broker server time; default timezone UTC unless overridden.
- Volume is in lots; notional = volume x price x contract size (default 1,
  correct for most crypto CFDs, wrong for FX - flagged as a warning).
- Net PnL = Profit + Commission + Swap; fees = |Commission|.
- S / L or T / P of 0 means "not set".
"""

from __future__ import annotations

from collections.abc import Mapping

from quorum.ingestion.mapping import Record
from quorum.ingestion.parse import norm_header, parse_number
from quorum.ingestion.presets.base import RoundTripPreset

CONTRACT_SIZE = 1.0


def _cell(raw: Mapping[str, str], name: str) -> float:
    for col, val in raw.items():
        if norm_header(col) == name and val.strip():
            return parse_number(val)
    return 0.0


def _post(rec: Record, raw: Mapping[str, str]) -> None:
    for key in ("stop_price", "target_price"):
        if rec.get(key) == 0.0:
            del rec[key]
    commission = _cell(raw, "commission")
    swap = _cell(raw, "swap")
    if "realized_pnl" in rec:
        rec["realized_pnl"] = float(rec["realized_pnl"]) + commission + swap  # type: ignore[arg-type]
        rec.setdefault("_derived", set()).add("realized_pnl")  # type: ignore[attr-defined]
    rec["fees"] = abs(commission)
    qty = rec.get("quantity")
    price = rec.get("entry_price")
    if isinstance(qty, float) and isinstance(price, float):
        rec["notional"] = qty * price * CONTRACT_SIZE
        rec.setdefault("_derived", set()).add("notional")  # type: ignore[attr-defined]


PRESET = RoundTripPreset(
    id="mt5_history",
    aliases={
        "opened_at": ("time",),
        "trade_id": ("position",),
        "symbol": ("symbol",),
        "side": ("type",),
        "quantity": ("volume",),
        "entry_price": ("price",),
        "stop_price": ("s / l", "s/l", "sl"),
        "target_price": ("t / p", "t/p", "tp"),
        "closed_at": ("time.1",),
        "exit_price": ("price.1",),
        "realized_pnl": ("profit",),
    },
    detect_fields=frozenset(
        {
            "opened_at",
            "closed_at",
            "symbol",
            "side",
            "quantity",
            "entry_price",
            "exit_price",
            "realized_pnl",
        }
    ),
    instrument_type="cfd",
    side_values={"long": ["buy"], "short": ["sell"]},
    datetime_format="%Y.%m.%d %H:%M:%S",
    warnings=(
        "mt5_history preset is unverified against a real export",
        "MT5 times read as UTC; pass --timezone if your broker server uses another zone",
        "MT5 notional assumes contract size 1 (crypto CFDs); FX/metals need a contract size",
    ),
    postprocess=_post,
)
