"""Analytics routes (STE-3, D-034): one session, or an account since its last reset."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from quorum.api.accounts import utc
from quorum.api.sim import shift_ms
from quorum.db.models import SessionEventRow, SessionRow, SimulationRunRow, TradingAccountRow
from quorum.db.session import Database
from quorum.engine.analytics import AnalyticsOut, analytics
from quorum.schemas.canonical import AccountInfo, CanonicalSession, SourceInfo
from quorum.sim.engine import SimState


def get_db(request: Request) -> Iterator[Session]:
    database: Database = request.app.state.db
    yield from database.session()


DB = Annotated[Session, Depends(get_db)]


def _slippage(s: Session, run_id: str) -> float:
    rows = s.scalars(
        select(SessionEventRow.payload_json).where(
            SessionEventRow.run_id == run_id, SessionEventRow.event_type == "fill"
        )
    )
    total = 0.0
    for raw in rows:
        p = json.loads(raw)
        total += float(p.get("slippage") or 0.0) * float(p.get("qty") or 0.0)
    return total


def _shown(canonical: CanonicalSession, run: SimulationRunRow | None) -> CanonicalSession:
    """Hidden-date simulator sessions: shift trade times like everything else shown (B09)."""
    if run is None:
        return canonical
    sh = shift_ms(SimState.model_validate_json(run.state_json).spec)
    if not sh:
        return canonical

    def mv(t: datetime) -> datetime:
        return datetime.fromtimestamp(t.timestamp() - sh / 1000, tz=UTC)

    trades = [
        t.model_copy(update={"opened_at": mv(t.opened_at), "closed_at": mv(t.closed_at)})
        for t in canonical.trades
    ]
    return canonical.model_copy(update={"trades": trades})


def analytics_router() -> APIRouter:
    router = APIRouter(tags=["analytics"])

    @router.get("/api/sessions/{session_id}/analytics", response_model=AnalyticsOut)
    def session_analytics(session_id: str, s: DB) -> AnalyticsOut:
        row = s.get(SessionRow, session_id)
        if row is None:
            raise HTTPException(404, "session not found")
        canonical = CanonicalSession.model_validate_json(row.session_json)
        run = s.scalars(
            select(SimulationRunRow).where(SimulationRunRow.session_id == session_id)
        ).first()
        slip = _slippage(s, run.id) if run is not None else None
        return analytics(_shown(canonical, run), scope="session", slippage_cost=slip)

    @router.get("/api/accounts/{account_id}/analytics", response_model=AnalyticsOut)
    def account_analytics(account_id: str, s: DB) -> AnalyticsOut:
        acc = s.get(TradingAccountRow, account_id)
        if acc is None:
            raise HTTPException(404, "account not found")
        since = utc(acc.reset_at)
        runs = [
            r
            for r in s.scalars(
                select(SimulationRunRow)
                .where(
                    SimulationRunRow.account_id == account_id,
                    SimulationRunRow.session_id.is_not(None),
                )
                .order_by(SimulationRunRow.created_at)
            )
            if since is None or (utc(r.created_at) or since) >= since
        ]
        trades = []
        slip = 0.0
        first: CanonicalSession | None = None
        origins = set()
        for r in runs:
            sess = s.get(SessionRow, r.session_id)
            if sess is None:
                continue
            c = _shown(CanonicalSession.model_validate_json(sess.session_json), r)
            first = first or c
            trades.extend(sorted(c.trades, key=lambda t: (t.closed_at, t.trade_id)))
            origins.add(c.data_origin)
            slip += _slippage(s, r.id)
        base = first or CanonicalSession(
            session_id=account_id,
            mode="simulation",
            source=SourceInfo(kind="sim", sha256=account_id),
            trades=[],
            created_at=datetime.now(UTC),
        )
        merged = base.model_copy(
            update={
                "session_id": account_id,
                "trades": trades,
                "decisions": [],
                "account": AccountInfo(
                    starting_balance=acc.starting_balance,
                    currency=acc.currency,
                    balance_provenance="reported",
                ),
                # one synthetic session makes the whole view synthetic (CLAUDE.md integrity)
                "data_origin": "synthetic" if "synthetic" in origins else "real",
            }
        )
        out = analytics(
            merged, scope="account", slippage_cost=slip if runs else None, keep_order=True
        )
        out.notes.append(
            f"{len(runs)} finished sessions since "
            + ("the account was opened" if since is None else "the last reset")
            + "."
        )
        return out

    return router
