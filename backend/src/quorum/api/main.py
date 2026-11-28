"""FastAPI app: uploads -> sessions -> report / prop check. Business logic stays in engine/.

Run: uv run uvicorn --factory quorum.api.main:create_app --reload   (from backend/)
If web/dist exists, the built web app is served at / from the same origin.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from quorum.api.accounts import accounts_router
from quorum.api.analytics import analytics_router
from quorum.api.ensemble import ensemble_router
from quorum.api.progress import progress_router
from quorum.api.schemas import (
    EquityOut,
    EquityPoint,
    IngestFailure,
    IngestIn,
    PropIn,
    SessionListItem,
    SessionOut,
    TradeOut,
    TradesOut,
    UploadOut,
)
from quorum.api.sim import sim_router
from quorum.api.sim_market import FileMarket, SimMarket
from quorum.db.models import (
    PropRunRow,
    ReportRow,
    SessionRow,
    SimulationRunRow,
    UploadRow,
    new_id,
)
from quorum.db.session import PRIVATE_DIR, REPO_ROOT, Database
from quorum.engine.context import build_context
from quorum.engine.prop.evaluator import evaluate
from quorum.engine.prop.ruleset import load_ruleset, preset_ids
from quorum.engine.prop.sim_eval import evaluate_sim
from quorum.engine.systematic.metrics import equity_curve
from quorum.ensemble.comparator import Comparison, archetype_similarity
from quorum.ensemble.llm import LLMClient
from quorum.ingestion.errors import IngestError
from quorum.ingestion.ingest import ingest_bytes, read_table
from quorum.ingestion.mapping import ALL_FIELDS, REQUIRED_FIELDS
from quorum.ingestion.presets import detect
from quorum.report.build import build_report
from quorum.schemas.canonical import CanonicalSession, CanonicalTrade
from quorum.schemas.prop import PropResult, RuleSet
from quorum.schemas.report import IngestionSummary, Report
from quorum.sim.engine import SimState

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_SUFFIXES = (".csv", ".txt", ".xlsx", ".xlsm")


def _safe_name(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name)[:120]
    return stem or "upload"


def get_db(request: Request) -> Iterator[Session]:
    database: Database = request.app.state.db
    yield from database.session()


DB = Annotated[Session, Depends(get_db)]


def create_app(
    db_url: str | None = None,
    uploads_dir: Path | None = None,
    sim_market: SimMarket | None = None,
    llm_factory: Callable[[], LLMClient | None] | None = None,
) -> FastAPI:
    db = Database(db_url)
    env_dir = os.environ.get("QUORUM_UPLOADS_DIR")
    up_dir = uploads_dir or (Path(env_dir) if env_dir else PRIVATE_DIR / "uploads")
    up_dir.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title="Quorum API", version="0.4.0")
    app.state.db = db
    sim_csv = os.environ.get("QUORUM_SIM_BARS_CSV")
    if sim_csv and sim_market is None:  # offline candle files for e2e (os.pathsep-separated)
        sim_market = FileMarket(sim_csv.split(os.pathsep))
    app.include_router(sim_router(sim_market))
    app.include_router(accounts_router())
    app.include_router(analytics_router())
    app.include_router(ensemble_router(sim_market, llm_factory))
    app.include_router(progress_router())

    @app.exception_handler(IngestError)
    async def _ingest_error(_: Request, exc: IngestError) -> JSONResponse:
        body = IngestFailure(error=str(exc), row_errors=exc.errors[:200])
        return JSONResponse(status_code=422, content=body.model_dump(mode="json"))

    def _session_row(s: Session, session_id: str) -> SessionRow:
        row = s.get(SessionRow, session_id)
        if row is None:
            raise HTTPException(404, "session not found")
        return row

    def _session_out(s: Session, row: SessionRow) -> SessionOut:
        upload = s.get(UploadRow, row.upload_id) if row.upload_id else None
        report = s.scalars(
            select(ReportRow)
            .where(ReportRow.session_id == row.id)
            .order_by(ReportRow.created_at.desc())
        ).first()
        canonical = CanonicalSession.model_validate_json(row.session_json)
        ing = json.loads(row.ingestion_json)
        return SessionOut(
            session_id=row.id,
            upload_id=row.upload_id or "",
            filename=upload.filename if upload else (canonical.source.filename or ""),
            preset=row.preset,
            data_origin=canonical.data_origin,
            n_trades=len(canonical.trades),
            capabilities=sorted(canonical.capabilities),
            starting_balance=row.starting_balance,
            ingestion=IngestionSummary.model_validate(ing["summary"]),
            warnings=ing["warnings"],
            report_id=report.id if report else "",
            created_at=row.created_at,
        )

    # --- health / profiles --------------------------------------------------------

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/profiles", response_model=list[RuleSet])
    def profiles() -> list[RuleSet]:
        return [load_ruleset(p) for p in preset_ids()]

    # --- uploads -----------------------------------------------------------------------

    @app.post("/api/uploads", response_model=UploadOut)
    async def upload(s: DB, file: Annotated[UploadFile, File()]) -> UploadOut:
        name = file.filename or "upload.csv"
        if not name.lower().endswith(ALLOWED_SUFFIXES):
            raise HTTPException(415, "upload a .csv or .xlsx file")
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "file is larger than 20 MB")
        if not data:
            raise HTTPException(400, "file is empty")
        headers, rows = read_table(data, name)
        preset = detect(headers)
        uid = new_id()
        path = up_dir / f"{uid}_{_safe_name(name)}"
        path.write_bytes(data)
        s.add(
            UploadRow(
                id=uid,
                filename=name,
                sha256=hashlib.sha256(data).hexdigest(),
                size_bytes=len(data),
                stored_path=str(path),
                detected_preset=preset,
                headers_json=json.dumps(headers),
                n_rows=len(rows),
                status="detected" if preset else "needs_mapping",
            )
        )
        s.commit()
        return UploadOut(
            upload_id=uid,
            filename=name,
            n_rows=len(rows),
            headers=headers,
            sample_rows=rows[:5],
            detected_preset=preset,
            needs_mapping=preset is None,
            canonical_fields=list(ALL_FIELDS),
            required_fields=list(REQUIRED_FIELDS),
        )

    @app.post(
        "/api/uploads/{upload_id}/ingest",
        response_model=SessionOut,
        responses={422: {"model": IngestFailure}},
    )
    def ingest(upload_id: str, body: IngestIn, s: DB) -> SessionOut:
        up = s.get(UploadRow, upload_id)
        if up is None:
            raise HTTPException(404, "upload not found")
        if body.preset is None and body.mapping is None and up.detected_preset is None:
            raise HTTPException(400, "this file needs a column mapping")
        data = Path(up.stored_path).read_bytes()
        res = ingest_bytes(
            data,
            filename=up.filename,
            preset=body.preset,
            mapping=body.mapping,
            timezone=body.timezone,
            starting_balance=body.starting_balance,
        )
        summary = IngestionSummary(
            preset=res.preset,
            n_rows=res.n_rows,
            n_valid_rows=res.n_valid_rows,
            row_errors=res.errors[:200],
            row_warnings=res.row_warnings[:200],
        )
        row = SessionRow(
            id=new_id(),
            upload_id=up.id,
            preset=res.preset,
            mapping_json=body.mapping.model_dump_json() if body.mapping else None,
            starting_balance=res.session.account.starting_balance,
            data_origin=res.session.data_origin,
            session_json=res.session.model_dump_json(),
            ingestion_json=json.dumps(
                {"summary": summary.model_dump(mode="json"), "warnings": res.warnings}
            ),
        )
        s.add(row)
        s.flush()  # session row must exist before its report (foreign key)
        report = build_report(res.session, warnings=res.warnings, ingestion=summary)
        s.add(
            ReportRow(
                session_id=row.id,
                rules_version=report.rules_version,
                report_json=report.model_dump_json(),
            )
        )
        up.status = "ingested"
        s.commit()
        return _session_out(s, row)

    # --- sessions ------------------------------------------------------------------------

    @app.get("/api/sessions", response_model=list[SessionListItem])
    def list_sessions(s: DB, limit: int = Query(50, ge=1, le=500)) -> list[SessionListItem]:
        """Stored sessions, newest first (PD-5 history). Read-only."""
        rows = s.scalars(select(SessionRow).order_by(SessionRow.created_at.desc()).limit(limit))
        out: list[SessionListItem] = []
        for row in rows:
            canonical = CanonicalSession.model_validate_json(row.session_json)
            upload = s.get(UploadRow, row.upload_id) if row.upload_id else None
            sim = row.preset == "simulator"
            out.append(
                SessionListItem(
                    session_id=row.id,
                    kind="simulator" if sim else "upload",
                    title="Simulator session"
                    if sim
                    else (upload.filename if upload else (canonical.source.filename or "Upload")),
                    preset=row.preset,
                    data_origin=canonical.data_origin,
                    n_trades=len(canonical.trades),
                    created_at=row.created_at,
                )
            )
        return out

    @app.get("/api/sessions/{session_id}", response_model=SessionOut)
    def get_session(session_id: str, s: DB) -> SessionOut:
        return _session_out(s, _session_row(s, session_id))

    def _trade_out(t: CanonicalTrade) -> TradeOut:
        no_time = t.field_provenance.get("closed_at") == "missing"
        no_open = t.field_provenance.get("opened_at") == "missing"
        return TradeOut(
            trade_id=t.trade_id,
            symbol=t.symbol,
            side=t.side,
            opened_at=None if no_open else t.opened_at,
            closed_at=None if no_time else t.closed_at,
            entry_price=t.entry_price,
            exit_price=t.exit_price,
            quantity=t.quantity,
            notional=t.notional,
            fees=t.fees,
            net_pnl=t.net_pnl,
            r_multiple=t.r_multiple,
            outcome=t.outcome,
            setup_tag=t.setup_tag,
            exit_reason=t.exit_reason,
            field_provenance=dict(t.field_provenance),
        )

    @app.get("/api/sessions/{session_id}/trades", response_model=TradesOut)
    def trades(
        session_id: str,
        s: DB,
        ids: Annotated[str | None, Query(description="comma-separated trade ids")] = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 20,
    ) -> TradesOut:
        canonical = CanonicalSession.model_validate_json(_session_row(s, session_id).session_json)
        rows = canonical.trades
        if ids:
            wanted = set(ids.split(","))
            rows = [t for t in rows if t.trade_id in wanted]
        return TradesOut(
            session_id=session_id,
            n_trades=len(canonical.trades),
            trades=[_trade_out(t) for t in rows[:limit]],
        )

    @app.get("/api/sessions/{session_id}/equity", response_model=EquityOut)
    def equity(session_id: str, s: DB) -> EquityOut:
        canonical = CanonicalSession.model_validate_json(_session_row(s, session_id).session_json)
        curve, by_close = equity_curve(build_context(canonical))
        return EquityOut(
            session_id=session_id,
            currency=canonical.account.currency,
            start_balance=canonical.account.starting_balance,
            points=[
                EquityPoint(trade_id=t.trade_id, outcome=t.outcome, balance=float(b))
                for t, b in zip(by_close, curve[1:], strict=True)
            ],
        )

    @app.get("/api/sessions/{session_id}/report", response_model=Report)
    def report(session_id: str, s: DB) -> Report:
        _session_row(s, session_id)
        row = s.scalars(
            select(ReportRow)
            .where(ReportRow.session_id == session_id)
            .order_by(ReportRow.created_at.desc())
        ).first()
        if row is None:
            raise HTTPException(404, "no report for this session")
        return Report.model_validate_json(row.report_json)

    @app.get("/api/sessions/{session_id}/compare", response_model=Comparison)
    def compare(session_id: str, s: DB) -> Comparison:
        """You vs personas from this session's report (METRICS.md §5)."""
        row = _session_row(s, session_id)
        report_row = s.scalars(
            select(ReportRow)
            .where(ReportRow.session_id == session_id)
            .order_by(ReportRow.created_at.desc())
        ).first()
        if report_row is None:
            raise HTTPException(404, "no report for this session")
        return archetype_similarity(
            CanonicalSession.model_validate_json(row.session_json),
            Report.model_validate_json(report_row.report_json),
        )

    @app.post("/api/sessions/{session_id}/prop", response_model=PropResult)
    def prop(session_id: str, body: PropIn, s: DB) -> PropResult:
        row = _session_row(s, session_id)
        if body.profile_id not in preset_ids():
            raise HTTPException(404, "unknown profile")
        canonical = CanonicalSession.model_validate_json(row.session_json)
        if body.sizing == "return_scaled" and canonical.account.starting_balance is None:
            raise HTTPException(400, "return scaling needs a starting balance")
        rs = load_ruleset(body.profile_id, account_size=body.account_size)
        ing = json.loads(row.ingestion_json)
        summary = IngestionSummary.model_validate(ing["summary"])
        run = s.scalars(
            select(SimulationRunRow).where(SimulationRunRow.session_id == session_id)
        ).first()
        if run is not None:  # simulator session: exact, bar-by-bar equity check
            st = SimState.model_validate_json(run.state_json)
            result = evaluate_sim(canonical, rs, st.marks, st.account_size, paths=body.paths)
            result.ingestion = summary
        else:
            result = evaluate(
                canonical,
                rs,
                sizing=None if body.sizing == "auto" else body.sizing,
                paths=body.paths,
                ingestion=summary,
            )
        result.notes.extend(ing["warnings"])
        s.add(
            PropRunRow(
                session_id=session_id,
                ruleset_id=rs.id,
                ruleset_version=rs.version,
                account_size=rs.account_size,
                sizing=result.sizing,
                result_json=result.model_dump_json(),
            )
        )
        s.commit()
        return result

    dist = REPO_ROOT / "web" / "dist"
    if dist.is_dir():
        if (dist / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            if path.startswith("api/"):
                raise HTTPException(404, "not found")
            candidate = (dist / path).resolve()
            if path and candidate.is_file() and dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")

    return app
