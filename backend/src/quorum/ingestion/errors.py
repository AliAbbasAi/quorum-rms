"""Row-level ingestion errors (SCHEMA.md §6)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

ErrorCode = Literal[
    "missing_value",
    "bad_number",
    "bad_datetime",
    "bad_side",
    "invalid_trade",
    "duplicate",
    "open_position",
    "unmapped_column",
]


class RowError(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, json_schema_serialization_defaults_required=True
    )

    row: int  # 1-based data row number in the source file (header excluded)
    field: str
    code: ErrorCode
    message: str


class IngestError(Exception):
    """Import failed. Carries the row-level errors that caused it."""

    def __init__(self, message: str, errors: list[RowError] | None = None) -> None:
        super().__init__(message)
        self.errors = errors or []
