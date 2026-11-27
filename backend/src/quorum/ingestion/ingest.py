"""CSV file -> CanonicalSession. Entry point for all journal imports."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
from pydantic import BaseModel, ConfigDict

from quorum import rules
from quorum.ingestion.aggregate import Fill, aggregate_fills
from quorum.ingestion.build import build_trade, trade_key
from quorum.ingestion.canonicalize import compute_capabilities
from quorum.ingestion.errors import IngestError, RowError
from quorum.ingestion.mapping import ColumnMapping, Record, extract_row, resolve_formats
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


DELIMITERS = (",", ";", "\t", "|")
UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")


def _decode(data: bytes) -> str:
    if data[:2] in UTF16_BOMS:  # Excel "Unicode text" (UTF-16 with BOM)
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _layout(text: str) -> tuple[str, int]:
    """(delimiter, header line index). The delimiter is the one that splits most of the first
    lines into the same number (>= 3) of fields; the header is the first line with that many
    fields, so title lines above it (report name, account) are skipped (D-035)."""
    lines = [ln for ln in text.splitlines()[:60]]
    best: tuple[int, str, int] | None = None
    for d in DELIMITERS:
        counts = [len(next(csv.reader([ln], delimiter=d))) if ln.strip() else 0 for ln in lines]
        common = Counter(c for c in counts if c >= 3).most_common(1)
        if not common:
            continue
        n, hits = common[0]
        if best is None or (hits, n) > (best[0], best[2]):
            best = (hits, d, n)
    if best is None:
        raise IngestError("could not find a table in this file (need at least 3 columns)")
    _, delim, n = best
    counts = [len(next(csv.reader([ln], delimiter=delim))) if ln.strip() else 0 for ln in lines]
    header = next(i for i, c in enumerate(counts) if c == n)
    return delim, header


def read_csv(data: bytes) -> tuple[list[str], list[dict[str, str]]]:
    text = _decode(data)
    delim, header = _layout(text)
    try:
        df = pd.read_csv(
            io.StringIO(text),
            dtype=str,
            keep_default_na=False,
            sep=delim,
            skiprows=header,
            engine="python",
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
        raise IngestError(f"could not read CSV: {exc}") from exc
    df.columns = pd.Index([norm_header(str(c)) for c in df.columns])
    headers = [str(c) for c in df.columns]
    rows: list[dict[str, str]] = [
        {str(k): str(v) for k, v in r.items()} for r in df.to_dict("records")
    ]
    return headers, rows


XLSX_MAGIC = b"PK\x03\x04"


def _cell_text(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    if isinstance(v, float):
        return repr(v)
    return str(v)


def read_xlsx(data: bytes) -> tuple[list[str], list[dict[str, str]]]:
    """First worksheet that has a header row (>= 3 non-empty cells); values as text.

    Duplicate headers get pandas-style suffixes (".1", ".2") so presets like MT5 keep working.
    """
    import openpyxl  # local import: only needed for workbooks

    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several unrelated types for bad files
        raise IngestError(f"could not read workbook: {exc}") from exc
    for ws in wb.worksheets:
        rows_iter = ws.iter_rows(values_only=True)
        header: list[str] | None = None
        rows: list[dict[str, str]] = []
        for raw in rows_iter:
            cells = [_cell_text(v).strip() for v in raw]
            if header is None:
                if sum(1 for c in cells if c) >= 3:
                    seen: dict[str, int] = {}
                    header = []
                    for c in cells:
                        name = norm_header(c) or "column"
                        k = seen.get(name, 0)
                        header.append(name if k == 0 else f"{name}.{k}")
                        seen[name] = k + 1
                continue
            if not any(cells):
                continue
            rows.append({h: (cells[i] if i < len(cells) else "") for i, h in enumerate(header)})
        if header is not None and rows:
            wb.close()
            return header, rows
    wb.close()
    raise IngestError("no worksheet with a header row and data was found")


def read_table(data: bytes, filename: str | None = None) -> tuple[list[str], list[dict[str, str]]]:
    """CSV or Excel workbook -> (normalised headers, rows of text)."""
    is_xlsx = data[:4] == XLSX_MAGIC or (filename or "").lower().endswith((".xlsx", ".xlsm"))
    return read_xlsx(data) if is_xlsx else read_csv(data)


_SUMMARY_RE = re.compile(r"^(grand\s+)?(sub)?(total|sum)s?\b", re.I)


def skip_kind(row: dict[str, str]) -> str | None:
    """'blank' for a row with no values, 'summary' for a Total / Sum line (D-035), else None."""
    cells = [v.strip() for v in row.values() if v and v.strip()]
    if not cells:
        return "blank"
    if _SUMMARY_RE.match(cells[0]):
        return "summary"
    return None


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
    mapping = resolve_formats(rows, mapping)
    records: list[tuple[int, Record]] = []
    errors: list[RowError] = []
    warns: list[RowError] = []
    for i, row in enumerate(rows, start=1):
        if skip_kind(row):
            continue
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
        if skip_kind(row):
            continue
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
    headers, rows = read_table(data, filename)
    if not rows or all(skip_kind(r) for r in rows):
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

    kinds = [skip_kind(r) for r in rows]
    n_rows = len(rows) - sum(k is not None for k in kinds)
    if "summary" in kinds:
        warnings.append(f"{kinds.count('summary')} total / summary rows skipped")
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
