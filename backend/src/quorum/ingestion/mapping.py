"""Column mapping contract and row extraction for round-trip CSVs (SCHEMA.md §6)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from quorum.ingestion.errors import RowError
from quorum.ingestion.parse import get_tz, parse_datetime, parse_number

REQUIRED_FIELDS: tuple[str, ...] = (
    "symbol",
    "side",
    "opened_at",
    "closed_at",
    "entry_price",
    "exit_price",
    "quantity",
)
NUMERIC_FIELDS: tuple[str, ...] = (
    "entry_price",
    "exit_price",
    "quantity",
    "notional",
    "fees",
    "realized_pnl",
    "stop_price",
    "target_price",
    "leverage",
    "adds_count",
    "adds_underwater",
)
DATETIME_FIELDS: tuple[str, ...] = ("opened_at", "closed_at", "planned_entry_time")
TEXT_FIELDS: tuple[str, ...] = ("trade_id", "symbol", "setup_tag", "notes", "data_origin")
OPTIONAL_FIELDS: tuple[str, ...] = tuple(
    f for f in (*NUMERIC_FIELDS, *DATETIME_FIELDS, *TEXT_FIELDS) if f not in REQUIRED_FIELDS
)
ALL_FIELDS: tuple[str, ...] = (*REQUIRED_FIELDS, *OPTIONAL_FIELDS)

DEFAULT_SIDE_VALUES: dict[str, list[str]] = {
    "long": ["long", "buy", "b", "l"],
    "short": ["short", "sell", "s"],
}


class ColumnMapping(BaseModel):
    """canonical_field -> source column (normalised header)."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    preset: str = "generic_roundtrip"
    columns: dict[str, str]
    timezone: str = "UTC"
    datetime_format: str | None = None
    side_values: dict[str, list[str]] = Field(
        default_factory=lambda: {k: list(v) for k, v in DEFAULT_SIDE_VALUES.items()}
    )
    starting_balance: float | None = Field(default=None, gt=0)
    # "sequence": the export has no timestamps; trades are ordered by file order and
    # opened_at/closed_at are placeholders marked `missing` (D-019).
    time_mode: Literal["timestamps", "sequence"] = "timestamps"
    # Mapped columns that the source computed rather than recorded (e.g. implied fees).
    derived_fields: list[str] = Field(default_factory=list)
    # D-035: number style and day/month order; "auto" is resolved per file before parsing
    decimal: Literal["auto", "point", "comma"] = "auto"
    date_order: Literal["auto", "ymd", "dmy", "mdy"] = "auto"

    def unmapped_required(self) -> list[str]:
        skip = {"opened_at", "closed_at"} if self.time_mode == "sequence" else set()
        return [f for f in REQUIRED_FIELDS if f not in self.columns and f not in skip]


Record = dict[str, object]


def parse_side(raw: str, side_values: Mapping[str, list[str]]) -> Literal["long", "short"]:
    v = raw.strip().lower()
    if v in [s.lower() for s in side_values.get("long", [])]:
        return "long"
    if v in [s.lower() for s in side_values.get("short", [])]:
        return "short"
    raise ValueError(f"unknown side value {raw!r}")


def extract_row(
    row: Mapping[str, str], row_no: int, mapping: ColumnMapping
) -> tuple[Record, list[RowError], list[RowError]]:
    """Convert one CSV row into a typed record.

    Returns (record, errors, warnings). Errors (required fields) invalidate the
    row; warnings (unparseable optional cells) only drop that field.
    """
    tz = get_tz(mapping.timezone)
    rec: Record = {}
    errs: list[RowError] = []
    warns: list[RowError] = []
    for fld, col in mapping.columns.items():
        raw = (row.get(col) or "").strip()
        required = fld in REQUIRED_FIELDS
        if not raw:
            if required:
                errs.append(
                    RowError(
                        row=row_no, field=fld, code="missing_value", message=f"{col!r} is empty"
                    )
                )
            continue
        try:
            value: object
            if fld == "side":
                value = parse_side(raw, mapping.side_values)
            elif fld in NUMERIC_FIELDS:
                num = parse_number(raw, "comma" if mapping.decimal == "comma" else "point")
                value = int(num) if fld in ("adds_count", "adds_underwater") else num
            elif fld in DATETIME_FIELDS:
                order = mapping.date_order if mapping.date_order != "auto" else "ymd"
                value = parse_datetime(raw, mapping.datetime_format, tz, order)
            else:
                value = raw
            rec[fld] = value
        except ValueError as exc:
            code = (
                "bad_side"
                if fld == "side"
                else "bad_datetime"
                if fld in DATETIME_FIELDS
                else "bad_number"
            )
            target = errs if required else warns
            target.append(RowError(row=row_no, field=fld, code=code, message=str(exc)))
    if mapping.derived_fields:
        rec["_derived"] = {f for f in mapping.derived_fields if f in rec}
    return rec, errs, warns


def is_datetime(v: object) -> bool:
    return isinstance(v, datetime)


def resolve_formats(rows: list[dict[str, str]], mapping: ColumnMapping) -> ColumnMapping:
    """Settle `decimal` and `date_order` for this file (D-035). Never guesses: a file that mixes
    styles, or whose dates could be read either way, is refused with what to choose."""
    from quorum.ingestion.errors import IngestError
    from quorum.ingestion.parse import detect_date_order, detect_decimal

    update: dict[str, object] = {}
    if mapping.decimal == "auto":
        nums = [
            row.get(col, "")
            for fld, col in mapping.columns.items()
            if fld in NUMERIC_FIELDS
            for row in rows
        ]
        found = detect_decimal(nums)
        if found == "conflict":
            raise IngestError(
                "this file mixes 1,234.56 and 1.234,56 number styles; choose the number format"
            )
        if found == "ambiguous":
            raise IngestError(
                "numbers like 1,234 could be a thousand or one-point-something and no number in "
                "the file decides it; choose the number format"
            )
        update["decimal"] = found
    if mapping.date_order == "auto" and not mapping.datetime_format:
        dates = [
            row.get(col, "")
            for fld, col in mapping.columns.items()
            if fld in DATETIME_FIELDS
            for row in rows
        ]
        order = detect_date_order(dates)
        if order == "conflict":
            raise IngestError("dates in this file are written both day-first and month-first")
        if order == "ambiguous":
            raise IngestError(
                "dates like 03/04/2024 could be day-first or month-first and no date in the file "
                "decides it; choose the date order"
            )
        update["date_order"] = order
    return mapping.model_copy(update=update)
