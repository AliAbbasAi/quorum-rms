"""Report contract. Every number is a `Measured`, except whitelisted counts."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from quorum.ingestion.errors import RowError
from quorum.schemas.measured import Measured

Lens = Literal["behavioral", "index", "systematic"]


class MetricResult(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str
    label: str
    lens: Lens
    measured: Measured
    components: dict[str, Measured] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


class ReportSource(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    kind: str
    preset: str | None
    filename: str | None
    sha256: str


class IngestionSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    preset: str
    # Whitelisted plain counts / row ids (not metrics)
    n_rows: int
    n_valid_rows: int
    row_errors: list[RowError] = Field(default_factory=list)
    row_warnings: list[RowError] = Field(default_factory=list)


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    session_id: str
    generated_at: datetime
    rules_version: str
    schema_version: str
    data_origin: Literal["real", "synthetic"]
    source: ReportSource
    capabilities: list[str]
    # Whitelisted plain counts (not metrics); see tests/unit/schemas/test_measured_only.py
    n_trades: int
    n_excluded_forced: int
    warnings: list[str] = Field(default_factory=list)
    ingestion: IngestionSummary | None = None
    behavioral: list[MetricResult]
    indices: list[MetricResult]
    systematic: list[MetricResult]
