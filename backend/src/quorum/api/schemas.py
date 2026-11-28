"""HTTP request/response models. Metrics are Measured (inside Report / PropResult).

D-024: raw imported trade fields (prices, quantities, PnL as recorded) are an echo of the
user's own input, shown with per-field provenance; they are whitelisted like counts and ids.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from quorum.ingestion.errors import RowError
from quorum.ingestion.mapping import ColumnMapping
from quorum.schemas.report import IngestionSummary


class UploadOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    upload_id: str
    filename: str
    n_rows: int
    headers: list[str]
    sample_rows: list[dict[str, str]]  # first rows as text, for the mapping step
    detected_preset: str | None
    needs_mapping: bool
    canonical_fields: list[str]  # targets for a column mapping
    required_fields: list[str]


class IngestIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    preset: str | None = None
    mapping: ColumnMapping | None = None
    starting_balance: float | None = Field(default=None, gt=0)
    timezone: str | None = None


class IngestFailure(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    error: str
    row_errors: list[RowError]


class SessionOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    session_id: str
    upload_id: str
    filename: str
    preset: str
    data_origin: Literal["real", "synthetic"]
    n_trades: int
    capabilities: list[str]
    starting_balance: float | None  # user input
    ingestion: IngestionSummary
    warnings: list[str]
    report_id: str
    created_at: datetime


class SessionListItem(BaseModel):
    """One stored session in the history list (PD-5): identity and counts, no metrics."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    session_id: str
    kind: Literal["upload", "simulator"]
    title: str
    preset: str
    data_origin: Literal["real", "synthetic"]
    n_trades: int
    created_at: datetime


class TradeOut(BaseModel):
    """One imported trade, echoed with where each field came from (D-024)."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    trade_id: str
    symbol: str
    side: str
    opened_at: datetime | None  # None when the export had no time
    closed_at: datetime | None
    entry_price: float
    exit_price: float
    quantity: float
    notional: float
    fees: float | None
    net_pnl: float
    r_multiple: float | None
    outcome: str
    setup_tag: str | None
    exit_reason: str | None = None  # manual / stop / target / liquidation / forced_end
    field_provenance: dict[str, str]


class TradesOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    session_id: str
    n_trades: int
    trades: list[TradeOut]


class EquityPoint(BaseModel):
    """Closed-trade account path, in close order (D-024 chart series)."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    trade_id: str
    outcome: str
    balance: float  # whitelisted chart series: start + cumulative net PnL


class EquityOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    session_id: str
    currency: str
    start_balance: float | None  # user input; None -> the path starts at 0
    points: list[EquityPoint]


class PropIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    profile_id: str
    account_size: float | None = Field(default=None, gt=0)
    sizing: Literal["auto", "return_scaled", "raw_dollars"] = "auto"
    paths: int = Field(default=10_000, ge=100, le=10_000)
