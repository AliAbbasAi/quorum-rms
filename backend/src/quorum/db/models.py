"""Persistence (ARCHITECTURE.md §6), minimal P3 set.

Versioned payloads are stored as JSON text. Reports and prop runs are immutable:
recomputation inserts a new row. Uploaded files live on disk under data/private/uploads.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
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


class TradingAccountRow(Base):
    """A simulated trading account that persists across sessions (D-032). Its balance is the sum of
    its ledger; a reset is a ledger entry, never a deletion."""

    __tablename__ = "trading_accounts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(80))
    currency: Mapped[str] = mapped_column(String(8), default="USDT")
    starting_balance: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16), default="active")  # active|breached|disabled
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LedgerRow(Base):
    """Append-only account ledger (D-032): deposit, reset, realized_pnl, fee, funding."""

    __tablename__ = "account_ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("trading_accounts.id"), index=True)
    run_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    kind: Mapped[str] = mapped_column(String(16))
    amount: Mapped[float] = mapped_column(Float)
    balance_after: Mapped[float] = mapped_column(Float)
    ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SessionEventRow(Base):
    """Append-only session event log (D-032). `event_time` is replay time; `seq` is per run."""

    __tablename__ = "session_events"
    __table_args__ = (UniqueConstraint("run_id", "seq", name="uq_session_events_run_seq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(32), index=True)
    account_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    seq: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(40))
    event_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    schema_version: Mapped[int] = mapped_column(Integer, default=1)
    payload_json: Mapped[str] = mapped_column(Text, default="{}")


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
    account_id: Mapped[str | None] = mapped_column(
        ForeignKey("trading_accounts.id"), index=True, nullable=True
    )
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


class EnsembleRunRow(Base):
    """A persona-ensemble run (D-036); `result_json` is the SimulationResult. Immutable."""

    __tablename__ = "ensemble_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    event_id: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(32))
    mode: Mapped[str] = mapped_column(String(24))
    seed: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    result_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentReactionRow(Base):
    """One persona's reaction in an ensemble run (ARCHITECTURE §6 `agent_reactions`)."""

    __tablename__ = "agent_reactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("ensemble_runs.id"), index=True)
    agent_key: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(16))
    attempts: Mapped[int] = mapped_column(Integer)
    reaction_json: Mapped[str] = mapped_column(Text)
