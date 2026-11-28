"""Progress routes (PD-4, D-042): read-only, computed from finished simulator sessions."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from quorum.db.models import SessionRow, SimulationRunRow
from quorum.db.session import Database
from quorum.progress import (
    ProgressOut,
    RunInput,
    RunProgressOut,
    RunResult,
    run_progress,
    score_run,
    summarize,
)
from quorum.schemas.canonical import CanonicalSession


def get_db(request: Request) -> Iterator[Session]:
    database: Database = request.app.state.db
    yield from database.session()


DB = Annotated[Session, Depends(get_db)]


def _results(s: Session) -> list[RunResult]:
    q = (
        select(SimulationRunRow)
        .where(SimulationRunRow.session_id.is_not(None), SimulationRunRow.status != "active")
        .order_by(SimulationRunRow.created_at)
    )
    out: list[RunResult] = []
    for run in s.scalars(q):
        row = s.get(SessionRow, run.session_id)
        if row is None:
            continue
        session = CanonicalSession.model_validate_json(row.session_json)
        out.append(
            score_run(
                RunInput(
                    run_id=run.id,
                    session=session,
                    breached=run.status == "breached",
                    profile_id=run.profile_id,
                )
            )
        )
    return out


def progress_router() -> APIRouter:
    router = APIRouter(prefix="/api/progress", tags=["progress"])

    @router.get("", response_model=ProgressOut)
    def overall(s: DB) -> ProgressOut:
        return summarize(_results(s))

    @router.get("/runs/{run_id}", response_model=RunProgressOut)
    def one(run_id: str, s: DB) -> RunProgressOut:
        out = run_progress(_results(s), run_id)
        if out is None:
            raise HTTPException(404, "no finished simulator session with that id")
        return out

    return router
