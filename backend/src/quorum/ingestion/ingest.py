"""CSV file -> CanonicalSession. Entry point for all journal imports."""

from __future__ import annotations

import hashlib
import io
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
from pydantic import BaseModel, ConfigDict

from quorum import rules
from quorum.ingestion.aggregate import Fill, aggregate_fills
from quorum.ingestion.build import build_trade, trade_key
from quorum.ingestion.canonicalize import compute_capabilities
from quorum.ingestion.errors import IngestError, RowError
from quorum.ingestion.mapping import ColumnMapping, Record, extract_row
from quorum.ingestion.parse import norm_header
from quorum.ingestion.presets import ALL_PRESET_IDS, ROUNDTRIP_PRESETS, detect
from quorum.ingestion.presets import binance_futures_trade_history as binance
from quorum.schemas.canonical import (
    AccountInfo,
    CanonicalSession,
    CanonicalTrade,
    InstrumentType,
    SourceInfo,
)


class IngestResult(BaseModel):
    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    session: CanonicalSession
    preset: str
    n_rows: int
    n_valid_rows: int
    errors: list[RowError]
    row_warnings: list[RowError]
    warnings: list[str]


def read_csv(data: bytes) -> tuple[list[str], list[dict[str, str]]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    try:
        df = pd.read_csv(
            io.StringIO(text), dtype=str, keep_default_na=False, sep=None, engine="python"
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
        raise IngestError(f"could not read CSV: {exc}") from exc
    df.columns = pd.Index([norm_header(str(c)) for c in df.columns])
    headers = [str(c) for c in df.columns]
    rows: list[dict[str, str]] = [
        {str(k): str(v) for k, v in r.items()} for r in df.to_dict("records")
    ]
    return headers, rows


def _roundtrip_records(
    rows: list[dict[str, str]],
    preset_id: str,
    mapping: ColumnMapping,
) -> tuple[list[tuple[int, Record]], list[RowError], list[RowError]]:
    preset = ROUNDTRIP_PRESETS[preset_id]
    unmapped = [f for f in mapping.unmapped_required() if f not in preset.allow_missing]
    if unmapped:
        raise IngestError(
            "unmapped required fields: " + ", ".join(unmapped),
            [
                RowError(row=0, field=f, code="unmapped_column", message="no column mapped")
                for f in unmapped
            ],
        )
    records: list[tuple[int, Record]] = []
    errors: list[RowError] = []
    warns: list[RowError] = []
    for i, row in enumerate(rows, start=1):
        rec, errs, w = extract_row(row, i, mapping)
        warns.extend(w)
        if errs:
            errors.extend(errs)
            continue
        if preset.postprocess is not None:
            try:
                preset.postprocess(rec, row)
            except (ValueError, TypeError) as exc:
                errors.append(RowError(row=i, field="row", code="invalid_trade", message=str(exc)))
                continue
        records.append((i, rec))
    if mapping.time_mode == "sequence":
        assign_sequence_times(records)
    return records, errors, warns


# Placeholder clock for sequence-only exports. Never shown as a time; provenance `missing`.
SEQUENCE_EPOCH = datetime(2000, 1, 1, tzinfo=UTC)


def assign_sequence_times(records: list[tuple[int, Record]]) -> None:
    """File order -> strictly increasing placeholder open/close times, marked missing."""
    for k, (_, rec) in enumerate(records):
        opened = SEQUENCE_EPOCH + timedelta(minutes=2 * k)
        rec["opened_at"] = opened
        rec["closed_at"] = opened + timedelta(minutes=1)
        missing = rec.get("_missing")
        rec["_missing"] = {
            *(missing if isinstance(missing, set) else set()),
            "opened_at",
            "closed_at",
        }


def _fill_records(
    rows: list[dict[str, str]], headers: list[str], timezone: str
) -> tuple[list[tuple[int, Record]], list[RowError], list[RowError]]:
    cols = binance.resolve(headers)
    fills: list[Fill] = []
    errors: list[RowError] = []
    for i, row in enumerate(rows, start=1):
        fill, errs = binance.parse_fill(row, i, cols, timezone)
        if fill is None:
            errors.extend(errs)
        else:
            fills.append(fill)
    records, open_warnings = aggregate_fills(fills)
    return records, errors, open_warnings


def ingest_bytes(
    data: bytes,
    *,
    filename: str | None = None,
    preset: str | None = None,
    mapping: ColumnMapping | None = None,
    timezone: str | None = None,
    starting_balance: float | None = None,
    now: datetime | None = None,
) -> IngestResult:
    sha = hashlib.sha256(data).hexdigest()
    headers, rows = read_csv(data)
    if not rows:
        raise IngestError("file has no data rows")

    preset_id = preset or (mapping.preset if mapping else None) or detect(headers)
    if preset_id is None:
        raise IngestError(
            "could not detect the export format; supply a column mapping "
            f"(known presets: {', '.join(ALL_PRESET_IDS)})"
        )
    if preset_id not in ALL_PRESET_IDS:
        raise IngestError(f"unknown preset {preset_id!r}")

    warnings: list[str] = []
    instrument_type: InstrumentType
    if preset_id == binance.ID:
        records, errors, row_warnings = _fill_records(rows, headers, timezone or "UTC")
        instrument_type = "perp"
        warnings.extend(binance.WARNINGS)
    else:
        rt = ROUNDTRIP_PRESETS[preset_id]
        m = mapping or rt.mapping(headers, timezone)
        records, errors, row_warnings = _roundtrip_records(rows, preset_id, m)
        instrument_type = rt.instrument_type
        warnings.extend(rt.warnings)
        if starting_balance is None and m.starting_balance is not None:
            starting_balance = m.starting_balance

    trades: list[CanonicalTrade] = []
    seen: set[str] = set()
    origins: set[str] = set()
    for row_no, rec in records:
        origin = rec.get("data_origin")
        if isinstance(origin, str) and origin.strip():
            origins.add(origin.strip().lower())
        key = trade_key(rec)
        if key in seen:
            errors.append(
                RowError(
                    row=row_no,
                    field="row",
                    code="duplicate",
                    message="duplicate trade (same symbol/side/times/prices/qty)",
                )
            )
            continue
        trade, err = build_trade(rec, row_no, instrument_type)
        if err is not None:
            errors.append(err)
            continue
        assert trade is not None
        seen.add(key)
        trades.append(trade)

    n_rows = len(rows)
    bad_rows = {e.row for e in errors}
    n_valid = n_rows - len(bad_rows)
    if not trades:
        raise IngestError("no valid closed trades in file", errors)
    if n_valid / n_rows < rules.MIN_VALID_ROW_FRAC:
        raise IngestError(
            f"only {n_valid}/{n_rows} rows valid (< {rules.MIN_VALID_ROW_FRAC:.0%})", errors
        )
    if errors:
        warnings.append(f"{len(bad_rows)} of {n_rows} rows skipped; see errors")
    if any(t.field_provenance.get("closed_at") == "missing" for t in trades):
        warnings.append(
            "export has no timestamps: trade order taken from the file; timing, per-day, "
            "session and position-overlap metrics are not computable"
        )
    elif any(t.field_provenance.get("opened_at") == "missing" for t in trades):
        warnings.append("export has no opening times; hold-time and re-entry features limited")

    trades.sort(key=lambda t: (t.opened_at, t.closed_at, t.trade_id))
    account = AccountInfo(
        starting_balance=starting_balance,
        balance_provenance="user_input" if starting_balance is not None else "missing",
    )
    session = CanonicalSession(
        session_id=f"sess-{sha[:12]}",
        mode="journal",
        source=SourceInfo(kind="csv", preset=preset_id, filename=filename, sha256=sha),
        account=account,
        capabilities=compute_capabilities(trades, account),
        trades=trades,
        data_origin="synthetic" if "synthetic" in origins else "real",
        created_at=now or datetime.now(UTC),
    )
    return IngestResult(
        session=session,
        preset=preset_id,
        n_rows=n_rows,
        n_valid_rows=n_valid,
        errors=errors,
        row_warnings=row_warnings,
        warnings=warnings,
    )


def ingest_csv(path: Path | str, **kwargs: object) -> IngestResult:
    p = Path(path)
    return ingest_bytes(p.read_bytes(), filename=p.name, **kwargs)  # type: ignore[arg-type]
