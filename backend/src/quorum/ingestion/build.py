"""Typed record -> CanonicalTrade, with derived fields and per-field provenance."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from datetime import datetime
from typing import cast

from pydantic import ValidationError

from quorum.ingestion.canonicalize import classify_outcome
from quorum.ingestion.errors import RowError
from quorum.ingestion.mapping import Record
from quorum.schemas.canonical import CanonicalTrade, FieldProv, InstrumentType, Side, side_sign

TRACKED_FIELDS: tuple[str, ...] = (
    "symbol",
    "side",
    "opened_at",
    "closed_at",
    "entry_price",
    "exit_price",
    "quantity",
    "notional",
    "leverage",
    "fees",
    "realized_pnl",
    "stop_price",
    "target_price",
    "risk_amount",
    "r_multiple",
    "adds_count",
    "adds_underwater",
    "first_entry_price",
    "setup_tag",
    "planned_entry_time",
)
CANONICAL_INPUTS: frozenset[str] = frozenset({*TRACKED_FIELDS, "trade_id", "notes", "exit_reason"})

# Record keys starting with "_" carry metadata, not values:
#   _derived: set[str]  fields computed by the preset/aggregator rather than reported
#   _missing: set[str]  fields filled with a placeholder because the export lacks them


def _f(rec: Record, key: str) -> float | None:
    v = rec.get(key)
    return float(cast(float, v)) if v is not None else None


def trade_key(rec: Record) -> str:
    parts = [
        str(rec.get("symbol", "")).upper(),
        str(rec.get("side")),
        cast(datetime, rec["opened_at"]).isoformat(),
        cast(datetime, rec["closed_at"]).isoformat(),
        f"{_f(rec, 'entry_price'):.10g}",
        f"{_f(rec, 'exit_price'):.10g}",
        f"{_f(rec, 'quantity'):.10g}",
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def build_trade(
    rec: Record, row_no: int, instrument_type: InstrumentType
) -> tuple[CanonicalTrade | None, RowError | None]:
    derived = set(cast(Iterable[str], rec.get("_derived", ())))
    missing = set(cast(Iterable[str], rec.get("_missing", ())))
    values: dict[str, object] = {k: v for k, v in rec.items() if k in CANONICAL_INPUTS}

    entry = _f(rec, "entry_price")
    exit_ = _f(rec, "exit_price")
    qty = _f(rec, "quantity")
    if entry is None or exit_ is None or qty is None or entry <= 0 or qty <= 0:
        return None, RowError(
            row=row_no,
            field="entry_price",
            code="invalid_trade",
            message="entry/exit price and quantity must be positive",
        )
    side = cast(Side, rec.get("side"))

    if values.get("notional") is None:
        values["notional"] = abs(entry * qty)
        derived.add("notional")
    notional = cast(float, values["notional"])

    fees = _f(rec, "fees")
    if fees is not None:
        values["fees"] = abs(fees)
    if values.get("realized_pnl") is not None:
        pnl_source = "derived" if "realized_pnl" in derived else "reported"
        net = cast(float, values["realized_pnl"])
    else:
        pnl_source = "derived"
        net = side_sign(side) * (exit_ - entry) * qty - (abs(fees) if fees is not None else 0.0)
        values["realized_pnl"] = net
        derived.add("realized_pnl")

    stop = _f(rec, "stop_price")
    risk: float | None = None
    if stop is not None and stop != entry:
        risk = abs(entry - stop) * qty
        values["risk_amount"] = risk
        values["r_multiple"] = net / risk
        derived.update({"risk_amount", "r_multiple"})

    values["outcome"] = classify_outcome(
        net, risk, notional, abs(fees) if fees is not None else None
    )
    values["pnl_source"] = pnl_source
    values["instrument_type"] = instrument_type
    values["source_row"] = row_no
    values["origin"] = "derived" if "_aggregated" in rec else "observed"
    if not values.get("trade_id"):
        values["trade_id"] = f"r{row_no}-{trade_key(rec)[:8]}"

    prov: dict[str, FieldProv] = {}
    for fld in TRACKED_FIELDS:
        if fld in missing or values.get(fld) is None:
            prov[fld] = "missing"
        elif fld in derived:
            prov[fld] = "derived"
        else:
            prov[fld] = "reported"
    values["field_provenance"] = prov

    try:
        return CanonicalTrade.model_validate(values), None
    except ValidationError as exc:
        first = exc.errors()[0]
        loc = ".".join(str(p) for p in first["loc"]) or "trade"
        return None, RowError(row=row_no, field=loc, code="invalid_trade", message=first["msg"])
