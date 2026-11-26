"""Persistence (ARCHITECTURE.md §6), minimal P3 set.

Versioned payloads are stored as JSON text. Reports and prop runs are immutable:
recomputation inserts a new row. Uploaded files live on disk under data/private/uploads.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def new_id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class UploadRow(Base):
    __tablename__ = "uploads"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    stored_path: Mapped[str] = mapped_column(Text)
    detected_preset: Mapped[str | None] = mapped_column(String(64), nullable=True)
    headers_json: Mapped[str] = mapped_column(Text)
    n_rows: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))  # detected | needs_mapping | ingested
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SessionRow(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    upload_id: Mapped[str | None] = mapped_column(
        ForeignKey("uploads.id"), index=True, nullable=True
    )
    preset: Mapped[str] = mapped_column(String(64))
    mapping_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    starting_balance: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_origin: Mapped[str] = mapped_column(String(16))
    session_json: Mapped[str] = mapped_column(Text)  # CanonicalSession
    ingestion_json: Mapped[str] = mapped_column(Text)  # IngestionSummary + warnings
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SimulationRunRow(Base):
    """A replay simulator run; `state_json` is the engine's SimState (D-028)."""

    __tablename__ = "simulation_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    scenario_id: Mapped[str] = mapped_column(String(64))
    profile_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    account_size: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16))  # active | finished | breached
    data_origin: Mapped[str] = mapped_column(String(16))
    state_json: Mapped[str] = mapped_column(Text)
    session_id: Mapped[str | None] = mapped_column(ForeignKey("sessions.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReportRow(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    rules_version: Mapped[str] = mapped_column(String(32))
    report_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PropRunRow(Base):
    __tablename__ = "prop_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    ruleset_id: Mapped[str] = mapped_column(String(64))
    ruleset_version: Mapped[int] = mapped_column(Integer)
    account_size: Mapped[float] = mapped_column(Float)
    sizing: Mapped[str] = mapped_column(String(16))
    result_json: Mapped[str] = mapped_column(Text)  # PropResult
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
