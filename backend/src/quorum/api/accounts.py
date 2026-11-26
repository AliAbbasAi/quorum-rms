"""Simulated trading accounts (D-032): persist across sessions; the balance is the ledger.

Creating an account books a deposit; a reset books the amount that brings the balance back to the
starting balance. Ledger rows and session events are append-only (database triggers); nothing in
the application updates or deletes them.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from quorum.db.models import LedgerRow, SimulationRunRow, TradingAccountRow, new_id, utcnow
from quorum.db.session import Database


def get_db(request: Request) -> Iterator[Session]:
    database: Database = request.app.state.db
    yield from database.session()


DB = Annotated[Session, Depends(get_db)]


class AccountIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    name: str = Field(default="Practice account", min_length=1, max_length=80)
    starting_balance: float = Field(default=10_000, gt=0, le=10_000_000)


class TradingAccountOut(BaseModel):
    """Account state from the ledger (D-028 / D-032 whitelist: account bookkeeping, not metrics)."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str
    name: str
    currency: str
    starting_balance: float
    balance: float
    realized_pnl: float
    fees: float
    funding: float
    status: Literal["active", "breached", "disabled"]
    sessions: int
    active_session_id: str | None
    created_at: datetime
    reset_at: datetime | None


class LedgerEntryOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: int
    run_id: str | None
    kind: str
    amount: float
    balance_after: float
    ref: str | None
    event_time: datetime | None
    created_at: datetime


def balance(s: Session, account_id: str) -> float:
    last = s.scalars(
        select(LedgerRow.balance_after)
        .where(LedgerRow.account_id == account_id)
        .order_by(LedgerRow.id.desc())
        .limit(1)
    ).first()
    return float(last) if last is not None else 0.0


def append_ledger(
    s: Session,
    account_id: str,
    kind: str,
    amount: float,
    *,
    run_id: str | None = None,
    ref: str | None = None,
    event_time: datetime | None = None,
) -> float:
    """Append one entry; returns the new balance."""
    after = balance(s, account_id) + amount
    s.add(
        LedgerRow(
            account_id=account_id,
            run_id=run_id,
            kind=kind,
            amount=amount,
            balance_after=after,
            ref=ref,
            event_time=event_time,
        )
    )
    s.flush()
    return after


def create_account(s: Session, name: str, starting_balance: float) -> TradingAccountRow:
    acc = TradingAccountRow(
        id=new_id(), name=name, currency="USDT", starting_balance=starting_balance
    )
    s.add(acc)
    s.flush()
    append_ledger(s, acc.id, "deposit", starting_balance)
    return acc


def active_run(s: Session, account_id: str) -> SimulationRunRow | None:
    return s.scalars(
        select(SimulationRunRow).where(
            SimulationRunRow.account_id == account_id, SimulationRunRow.status == "active"
        )
    ).first()


def _out(s: Session, a: TradingAccountRow) -> TradingAccountOut:
    sums = dict(
        s.execute(
            select(LedgerRow.kind, func.sum(LedgerRow.amount))
            .where(LedgerRow.account_id == a.id)
            .group_by(LedgerRow.kind)
        ).all()
    )
    runs = s.scalar(
        select(func.count())
        .select_from(SimulationRunRow)
        .where(SimulationRunRow.account_id == a.id)
    )
    act = active_run(s, a.id)
    return TradingAccountOut(
        id=a.id,
        name=a.name,
        currency=a.currency,
        starting_balance=a.starting_balance,
        balance=balance(s, a.id),
        realized_pnl=float(sums.get("realized_pnl", 0.0)),
        fees=-float(sums.get("fee", 0.0)),
        funding=float(sums.get("funding", 0.0)),
        status=a.status,
        sessions=int(runs or 0),
        active_session_id=act.id if act else None,
        created_at=utc(a.created_at) or a.created_at,
        reset_at=utc(a.reset_at),
    )


def accounts_router() -> APIRouter:
    router = APIRouter(prefix="/api/accounts", tags=["accounts"])

    def get(s: Session, account_id: str) -> TradingAccountRow:
        a = s.get(TradingAccountRow, account_id)
        if a is None:
            raise HTTPException(404, "account not found")
        return a

    @router.post("", response_model=TradingAccountOut)
    def create(body: AccountIn, s: DB) -> TradingAccountOut:
        a = create_account(s, body.name, body.starting_balance)
        s.commit()
        return _out(s, a)

    @router.get("", response_model=list[TradingAccountOut])
    def list_(s: DB) -> list[TradingAccountOut]:
        rows = s.scalars(select(TradingAccountRow).order_by(TradingAccountRow.created_at.desc()))
        return [_out(s, a) for a in rows]

    @router.get("/{account_id}", response_model=TradingAccountOut)
    def read(account_id: str, s: DB) -> TradingAccountOut:
        return _out(s, get(s, account_id))

    @router.post("/{account_id}/reset", response_model=TradingAccountOut)
    def reset(account_id: str, s: DB) -> TradingAccountOut:
        a = get(s, account_id)
        if active_run(s, a.id) is not None:
            raise HTTPException(409, "end the running session before resetting this account")
        append_ledger(s, a.id, "reset", a.starting_balance - balance(s, a.id))
        a.status = "active"
        a.reset_at = utcnow()
        s.commit()
        return _out(s, a)

    @router.get("/{account_id}/ledger", response_model=list[LedgerEntryOut])
    def ledger(account_id: str, s: DB) -> list[LedgerEntryOut]:
        get(s, account_id)
        rows = s.scalars(
            select(LedgerRow).where(LedgerRow.account_id == account_id).order_by(LedgerRow.id)
        )
        return [
            LedgerEntryOut(
                id=r.id,
                run_id=r.run_id,
                kind=r.kind,
                amount=r.amount,
                balance_after=r.balance_after,
                ref=r.ref,
                event_time=utc(r.event_time),
                created_at=utc(r.created_at) or r.created_at,
            )
            for r in rows
        ]

    return router


def utc(t: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; every stored time is UTC, so say so on the way out."""
    return t.replace(tzinfo=UTC) if t is not None and t.tzinfo is None else t


def ms_to_dt(ms: int) -> datetime | None:
    return datetime.fromtimestamp(ms / 1000, tz=UTC) if ms else None
