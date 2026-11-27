"""Persona ensemble routes (P5, ENSEMBLE_SPEC §9)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from quorum.api.sim import Candle
from quorum.api.sim_market import BinanceMarket, FileMarket, SimMarket
from quorum.db.models import AgentReactionRow, EnsembleRunRow, SessionRow, SimulationRunRow
from quorum.db.session import Database
from quorum.ensemble.comparator import Comparison, policy_fit
from quorum.ensemble.graph import SimulationResult, run_ensemble
from quorum.ensemble.llm import AnthropicLLM, LLMClient, api_key
from quorum.ensemble.scenario import MIN_BARS, as_of_ms
from quorum.ensemble.schemas import STATES, EventSpec, Mode, list_events
from quorum.market.bars import Bars
from quorum.market.snapshot import visible
from quorum.schemas.canonical import CanonicalSession
from quorum.sim.engine import SimState

DAY_MS = 86_400_000
BAR_MS = 900_000
FIXTURE_EVENT = "fixture_window"


def get_db(request: Request) -> Iterator[Session]:
    database: Database = request.app.state.db
    yield from database.session()


DB = Annotated[Session, Depends(get_db)]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class StateOut(_M):
    id: str
    label: str


class EnsembleConfigOut(_M):
    events: list[EventSpec]
    states: list[StateOut]
    llm_available: bool
    llm_model: str | None


class EnsembleRunIn(_M):
    event_id: str
    state: str = "flat_after_loss"
    mode: Mode = "policy_only"
    seed: int = Field(default=1, ge=0)


class EnsembleRunOut(_M):
    run_id: str
    created_at: datetime
    event: EventSpec
    result: SimulationResult


def ensemble_router(
    market: SimMarket | None = None,
    llm_factory: Callable[[], LLMClient | None] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/ensemble", tags=["ensemble"])
    mkt: SimMarket = market or BinanceMarket()

    def make_llm() -> LLMClient | None:
        if llm_factory is not None:
            return llm_factory()
        key = api_key()
        return AnthropicLLM(key) if key else None

    def events() -> list[EventSpec]:
        out = list_events()
        if isinstance(mkt, FileMarket) and "1m" in mkt.files:  # offline e2e: the fixture window
            end = int(mkt.files["1m"].close_time[-1]) + 1
            stamp = datetime.fromtimestamp(end / 1000, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            out.append(
                EventSpec(
                    id=FIXTURE_EVENT,
                    label="Test window (fixture file)",
                    symbol=mkt.files["1m"].symbol,
                    interval="15m",
                    as_of=stamp,
                    window_days=3,
                    note="Offline candle fixture",
                )
            )
        return out

    def event(event_id: str) -> EventSpec:
        for e in events():
            if e.id == event_id:
                return e
        raise HTTPException(404, "event not found")

    def bars_for(ev: EventSpec) -> Bars:
        end = as_of_ms(ev)
        start = end - ev.window_days * DAY_MS - (MIN_BARS + 100) * BAR_MS
        try:
            return mkt.history(ev.symbol, ev.interval, start, end)
        except OSError as e:
            raise HTTPException(503, f"candles unavailable: {e}") from e

    @router.get("/config", response_model=EnsembleConfigOut)
    def config() -> EnsembleConfigOut:
        llm = make_llm()
        return EnsembleConfigOut(
            events=events(),
            states=[StateOut(id=k, label=v.label) for k, v in STATES.items()],
            llm_available=llm is not None,
            llm_model=llm.model_id if llm else None,
        )

    @router.get("/events/{event_id}/candles", response_model=list[Candle])
    def candles(event_id: str) -> list[Candle]:
        ev = event(event_id)
        end = as_of_ms(ev)
        b = visible(bars_for(ev), end).between(end - ev.window_days * DAY_MS, end)
        return [
            Candle(
                time=int(b.open_time[i]) // 1000,
                open=float(b.open[i]),
                high=float(b.high[i]),
                low=float(b.low[i]),
                close=float(b.close[i]),
                volume=float(b.volume[i]),
            )
            for i in range(len(b))
        ]

    @router.post("/runs", response_model=EnsembleRunOut)
    def create_run(body: EnsembleRunIn, s: DB) -> EnsembleRunOut:
        ev = event(body.event_id)
        st = STATES.get(body.state)
        if st is None:
            raise HTTPException(422, f"unknown state {body.state!r}")
        llm = make_llm() if body.mode == "policy_bounded_llm" else None
        if body.mode == "policy_bounded_llm" and llm is None:
            raise HTTPException(
                409, "the LLM mode needs ANTHROPIC_API_KEY in the repository's .env file"
            )
        try:
            result = run_ensemble(ev, bars_for(ev), st, body.mode, body.seed, llm)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        row = EnsembleRunRow(
            event_id=ev.id,
            state=st.kind,
            mode=body.mode,
            seed=body.seed,
            status=result.status,
            result_json=result.model_dump_json(),
        )
        s.add(row)
        s.flush()
        for r in result.reactions:
            s.add(
                AgentReactionRow(
                    run_id=row.id,
                    agent_key=r.agent_key,
                    status=r.status,
                    attempts=r.attempts,
                    reaction_json=r.model_dump_json(),
                )
            )
        s.commit()
        return EnsembleRunOut(run_id=row.id, created_at=row.created_at, event=ev, result=result)

    @router.get("/runs/{run_id}", response_model=EnsembleRunOut)
    def get_run(run_id: str, s: DB) -> EnsembleRunOut:
        row = s.get(EnsembleRunRow, run_id)
        if row is None:
            raise HTTPException(404, "run not found")
        return EnsembleRunOut(
            run_id=row.id,
            created_at=row.created_at.replace(tzinfo=row.created_at.tzinfo or UTC),
            event=event(row.event_id),
            result=SimulationResult.model_validate_json(row.result_json),
        )

    @router.get("/compare/simulator", response_model=Comparison)
    def compare_simulator(s: DB, account_id: str | None = None) -> Comparison:
        """Policy fit pooled over the finished simulator sessions (optionally one account's)."""
        q = select(SimulationRunRow).where(
            SimulationRunRow.session_id.is_not(None), SimulationRunRow.status != "active"
        )
        if account_id:
            q = q.where(SimulationRunRow.account_id == account_id)
        pairs: list[tuple[CanonicalSession, Bars]] = []
        for run in s.scalars(q.order_by(SimulationRunRow.created_at)):
            row = s.get(SessionRow, run.session_id)
            if row is None:
                continue
            spec = SimState.model_validate_json(run.state_json).spec
            try:
                bars = (
                    mkt.bars(spec)
                    if spec.interval == "15m"
                    else mkt.history(spec.symbol, "15m", spec.start_ms, spec.end_ms)
                )
            except OSError as e:
                raise HTTPException(503, f"candles unavailable: {e}") from e
            pairs.append((CanonicalSession.model_validate_json(row.session_json), bars))
        return policy_fit(pairs)

    return router
