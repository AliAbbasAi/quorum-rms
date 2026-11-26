"""Replay simulator routes (P4, D-028): start a run, view it, decide, end.

The client only ever sees bars up to the current decision point, with timestamps shifted
by whole weeks (weekday and time of day kept) so the real period is not shown. Hidden
context (setup quality, regime, bars after the window) never leaves the server.

D-028 whitelist: the live account state shown while playing (balance, equity, position,
prices, floors) is the simulator's own bookkeeping, like a broker screen, not a metric.
Metrics about the trader come from the report built when the run ends (Measured).
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from quorum import rules
from quorum.db.models import ReportRow, SessionRow, SimulationRunRow, new_id, utcnow
from quorum.db.session import Database
from quorum.engine.prop.ruleset import load_ruleset, preset_ids
from quorum.market.bars import Bars
from quorum.market.cache import load_bars
from quorum.report.build import build_report
from quorum.schemas.prop import RuleSet
from quorum.schemas.report import IngestionSummary
from quorum.sim.engine import (
    DecisionIn,
    SimError,
    SimState,
    allowed_actions,
    decide,
    end_now,
    equity,
    mark_shown,
    new_state,
    unrealized,
)
from quorum.sim.finalize import finalize
from quorum.sim.free import (
    ModifyIn,
    OrderIn,
    TpSlIn,
    advance,
    cancel_order,
    close_position,
    liquidation_price,
    max_leverage,
    modify_order,
    place_order,
    set_leverage,
    set_tpsl,
)
from quorum.sim.scenario import MarketContext, ScenarioSpec, build_context, pick_scenario

BarsLoader = Callable[[ScenarioSpec], Bars]
ScenarioPicker = Callable[[int, str | None, int], ScenarioSpec]
WEEK_MS = 7 * 24 * 3600 * 1000
ANCHOR_MS = int(datetime(2001, 1, 1, tzinfo=UTC).timestamp() * 1000)  # a Monday
SIM_PRESET = "simulator"


def default_loader(spec: ScenarioSpec) -> Bars:
    return load_bars(spec.symbol, spec.interval, spec.start_ms, spec.end_ms, market=spec.market)  # type: ignore[arg-type]


def csv_market(path: str) -> tuple[BarsLoader, ScenarioPicker]:
    """Offline market for e2e tests (QUORUM_SIM_BARS_CSV): every scenario starts at the
    first bar of a saved candle file instead of a random window fetched from Binance."""
    import pandas as pd

    from quorum.market.cache import from_frame

    name = Path(path).stem  # e.g. BTCUSDT-15m-futures-2024-03-11_16
    symbol, interval = name.split("-")[:2]
    bars = from_frame(symbol, interval, pd.read_csv(path))

    def loader(spec: ScenarioSpec) -> Bars:
        return bars.between(spec.start_ms, spec.end_ms)

    def picker(seed: int, _symbol: str | None, n_dps: int) -> ScenarioSpec:
        fits = (len(bars) - rules.SIM_WARMUP_BARS - rules.SIM_POST_BARS) // rules.SIM_DP_EVERY
        return ScenarioSpec(
            scenario_id=f"{symbol}-file-s{seed}",
            symbol=symbol,
            interval=interval,
            start_ms=int(bars.open_time[0]),
            seed=seed,
            n_dps=min(n_dps, fits),  # a short file gives a shorter session
        )

    return loader, picker


# --- request / response models -----------------------------------------------------------


class SimStartIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    profile_id: str | None = None  # play under live prop limits; None = no limits
    account_size: float = Field(default=10_000, gt=0, le=10_000_000)
    seed: int | None = Field(default=None, ge=0)
    symbol: Literal["BTCUSDT", "ETHUSDT"] | None = None
    # "synthetic" for scripted or test play (CLAUDE.md research integrity); a person = "real"
    data_origin: Literal["real", "synthetic"] = "real"
    # "free": the chart keeps running and the trader orders any time (D-029);
    # "guided": a decision every 4 candles (D-028)
    mode: Literal["free", "guided"] = "free"


class AdvanceIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    bars: int = Field(default=1, ge=1, le=20)


class Candle(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    time: int  # shifted epoch seconds (bar open)
    open: float
    high: float
    low: float
    close: float


class Marker(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    time: int  # shifted epoch seconds of the bar
    kind: Literal["entry", "add", "reduce", "exit", "stop", "target", "liquidation", "breach"]
    side: Literal["long", "short"]
    price: float


class OptionsOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    size_pct_equity: list[int]
    stop_atr_mult: list[float]
    target_r: list[int]
    reduce_fraction: list[int]


class DecisionPointOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    number: int  # 1-based count of decisions so far + 1
    scheduled_index: int | None  # 0-based scheduled DP, None for a post-outcome DP
    n_scheduled: int
    trigger: Literal["scheduled", "post_outcome"]
    allowed_actions: list[str]


class PositionOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    side: Literal["long", "short"]
    qty: float
    avg_entry: float
    stop: float | None
    target: float | None
    unrealized: float
    adds: int
    liquidation_price: float | None  # free play (D-030)
    margin: float  # position notional / leverage


class OpenOrderOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str
    side: Literal["buy", "sell"]
    type: Literal["limit", "stop_market"]
    price: float
    qty: float
    reduce_only: bool
    stop_price: float | None
    target_price: float | None


class CloseIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    pct: Literal[25, 50, 75, 100] = 100


class LeverageIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    leverage: float = Field(ge=1, le=125)


class AccountOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    account_size: float
    balance: float
    equity: float
    currency: str = "USDT"


class LimitsOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    profile_id: str
    display_name: str
    account_size: float
    daily_floor: float | None
    max_loss_floor: float | None
    open_risk_floor: float | None
    breach_rule: str | None
    breach_value_pct: float | None
    breach_limit_pct: float | None


class ClosedTradeOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    trade_id: str
    side: Literal["long", "short"]
    opened: int  # shifted epoch seconds
    closed: int
    entry_price: float
    exit_price: float
    net_pnl: float
    exit_reason: str


class SimView(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    run_id: str
    mode: Literal["free", "guided"]
    status: Literal["active", "finished", "breached"]
    symbol: str
    interval: str
    data_origin: str
    candles: list[Candle]  # from index `first_index` (the client asks only for new candles)
    first_index: int
    candles_shown: int  # trading-window candles revealed so far (excludes warm-up)
    window_candles: int  # trading-window length
    message: str | None  # why the last order was rejected, if it was
    markers: list[Marker]
    decision_point: DecisionPointOut | None
    options: OptionsOut
    account: AccountOut
    position: PositionOut | None
    limits: LimitsOut | None
    trades: list[ClosedTradeOut]
    decisions_made: int
    open_orders: list[OpenOrderOut]
    leverage: float
    max_leverage: float
    available: float  # equity less position margin (free play)
    session_id: str | None  # set once the run is finished: report and prop check live there


# --- helpers ---------------------------------------------------------------------------


def shift_ms(spec: ScenarioSpec) -> int:
    """Whole weeks between the real start and the display anchor (keeps weekday and time)."""
    return ((spec.start_ms - ANCHOR_MS) // WEEK_MS) * WEEK_MS


def _ruleset(st: SimState) -> RuleSet | None:
    return load_ruleset(st.profile_id, account_size=st.account_size) if st.profile_id else None


def _view(row: SimulationRunRow, st: SimState, bars: Bars, from_bar: int = 0) -> SimView:
    sh = shift_ms(st.spec)
    last = min(st.bar, st.spec.last_trade_bar)
    first = max(0, min(from_bar, last))

    def ts(ms: int) -> int:
        return (ms - sh) // 1000

    candles = [
        Candle(
            time=ts(int(bars.open_time[i])),
            open=float(bars.open[i]),
            high=float(bars.high[i]),
            low=float(bars.low[i]),
            close=float(bars.close[i]),
        )
        for i in range(first, last + 1)
    ]
    bar_open = {int(bars.close_time[i]): int(bars.open_time[i]) for i in range(last + 1)}
    markers: list[Marker] = []
    for d in st.decisions:
        ex = d.execution
        if ex.result != "filled" or ex.fill_price is None:
            continue
        kind = {
            "ENTER_LONG": "entry",
            "ENTER_SHORT": "entry",
            "ADD": "add",
            "REDUCE": "reduce",
            "EXIT": "exit",
        }.get(d.action)
        if kind is None:
            continue
        side = (
            "long"
            if d.action == "ENTER_LONG"
            else "short"
            if d.action == "ENTER_SHORT"
            else (d.state_before.position.side or "long")
        )
        as_of_ms = int(d.as_of.timestamp() * 1000)
        # guided: fills at the next bar's open; free play: at the visible bar's close (D-029)
        fill_ms = bar_open.get(as_of_ms, as_of_ms) if st.mode == "free" else as_of_ms + 1
        markers.append(Marker(time=ts(fill_ms), kind=kind, side=side, price=ex.fill_price))
    for t in st.trades:
        if t.exit_reason in ("stop", "target", "liquidation"):
            close_ms = int(t.closed_at.timestamp() * 1000)
            markers.append(
                Marker(
                    time=ts(bar_open.get(close_ms, close_ms)),
                    kind=t.exit_reason,
                    side=t.side,
                    price=t.exit_price,
                )
            )
    if st.status == "breached" and st.live and st.live.breach:
        b = st.live.breach.bar
        markers.append(
            Marker(
                time=ts(int(bars.open_time[b])),
                kind="breach",
                side="long",
                price=float(bars.low[b]),
            )
        )
    markers.sort(key=lambda m: m.time)

    price = float(bars.close[last])
    pos = st.position
    rs = _ruleset(st)
    limits = None
    if rs is not None and st.live is not None:
        br = st.live.breach
        limits = LimitsOut(
            profile_id=rs.id,
            display_name=rs.display_name,
            account_size=rs.account_size,
            daily_floor=st.live.floors.daily_floor,
            max_loss_floor=st.live.floors.max_loss_floor,
            open_risk_floor=st.live.floors.open_risk_floor,
            breach_rule=br.rule if br else None,
            breach_value_pct=br.value_pct if br else None,
            breach_limit_pct=br.limit if br else None,
        )
    dp = None
    if st.dp is not None and st.status == "active":
        dp = DecisionPointOut(
            number=len(st.decisions) + 1,
            scheduled_index=st.dp.k,
            n_scheduled=st.spec.n_dps,
            trigger=st.dp.trigger,
            allowed_actions=allowed_actions(st),
        )
    lastd = st.decisions[-1] if st.decisions else None
    return SimView(
        run_id=st.run_id,
        mode=st.mode,
        status=st.status,
        symbol=st.spec.symbol,
        interval=st.spec.interval,
        data_origin=row.data_origin,
        candles=candles,
        first_index=first,
        candles_shown=max(0, last - (st.spec.warmup_bars - 1)),
        window_candles=st.spec.last_trade_bar - (st.spec.warmup_bars - 1),
        message=lastd.execution.reject_reason
        if lastd and lastd.execution.result == "rejected"
        else None,
        markers=markers,
        decision_point=dp,
        options=OptionsOut(
            size_pct_equity=list(rules.SIM_SIZE_OPTIONS),
            stop_atr_mult=list(rules.SIM_STOP_OPTIONS),
            target_r=list(rules.SIM_TARGET_OPTIONS),
            reduce_fraction=list(rules.SIM_REDUCE_OPTIONS),
        ),
        account=AccountOut(
            account_size=st.account_size, balance=st.balance, equity=equity(st, price)
        ),
        position=PositionOut(
            side=pos.side,
            qty=pos.qty,
            avg_entry=pos.avg_entry,
            stop=pos.stop,
            target=pos.target,
            unrealized=unrealized(pos, price),
            adds=pos.adds,
            liquidation_price=liquidation_price(st) if st.mode == "free" else None,
            margin=pos.qty * price / st.leverage,
        )
        if pos
        else None,
        limits=limits,
        trades=[
            ClosedTradeOut(
                trade_id=t.trade_id,
                side=t.side,
                opened=ts(int(t.opened_at.timestamp() * 1000)),
                closed=ts(int(t.closed_at.timestamp() * 1000)),
                entry_price=t.entry_price,
                exit_price=t.exit_price,
                net_pnl=t.net_pnl,
                exit_reason=t.exit_reason or "",
            )
            for t in st.trades
        ],
        decisions_made=len(st.decisions),
        open_orders=[
            OpenOrderOut(
                id=o.id,
                side=o.side,
                type=o.type,
                price=o.price,
                qty=o.qty,
                reduce_only=o.reduce_only,
                stop_price=o.stop_price,
                target_price=o.target_price,
            )
            for o in st.orders
        ],
        leverage=st.leverage,
        max_leverage=max_leverage(rs),
        available=equity(st, price) - (pos.qty * price / st.leverage if pos else 0.0),
        session_id=row.session_id,
    )


def get_db(request: Request) -> Iterator[Session]:
    database: Database = request.app.state.db
    yield from database.session()


DB = Annotated[Session, Depends(get_db)]
FromBar = Annotated[int, Query(ge=0, description="return candles from this index on")]


def _now_ms() -> int:
    return int(time.time() * 1000)


# --- router -------------------------------------------------------------------------------


def sim_router(
    loader: BarsLoader = default_loader, picker: ScenarioPicker = pick_scenario
) -> APIRouter:
    router = APIRouter(prefix="/api/sim", tags=["simulator"])

    @lru_cache(maxsize=16)
    def market(spec_json: str) -> tuple[Bars, MarketContext]:
        spec = ScenarioSpec.model_validate_json(spec_json)
        try:
            bars = loader(spec)
        except Exception as exc:  # network or cache failure
            raise HTTPException(503, f"market data unavailable: {exc}") from exc
        if len(bars) < spec.total_bars or int(bars.open_time[0]) != spec.start_ms:
            raise HTTPException(503, "market data for this window is incomplete")
        bars = bars.slice(0, spec.total_bars)
        return bars, build_context(bars)

    def load(s: Session, run_id: str) -> tuple[SimulationRunRow, SimState, Bars, MarketContext]:
        row = s.get(SimulationRunRow, run_id)
        if row is None:
            raise HTTPException(404, "simulation not found")
        st = SimState.model_validate_json(row.state_json)
        bars, ctx = market(st.spec.model_dump_json())
        return row, st, bars, ctx

    def save(s: Session, row: SimulationRunRow, st: SimState, bars: Bars) -> None:
        row.state_json = st.model_dump_json()
        row.status = st.status
        row.updated_at = utcnow()
        if st.status != "active" and row.session_id is None:
            canonical = finalize(st, bars, data_origin=row.data_origin)  # type: ignore[arg-type]
            n = len(canonical.trades)
            summary = IngestionSummary(preset=SIM_PRESET, n_rows=n, n_valid_rows=n)
            sess = SessionRow(
                id=st.run_id,
                upload_id=None,
                preset=SIM_PRESET,
                mapping_json=None,
                starting_balance=st.account_size,
                data_origin=row.data_origin,
                session_json=canonical.model_dump_json(),
                ingestion_json=json.dumps(
                    {"summary": summary.model_dump(mode="json"), "warnings": []}
                ),
            )
            s.add(sess)
            s.flush()
            report = build_report(canonical, ingestion=summary)
            s.add(
                ReportRow(
                    session_id=sess.id,
                    rules_version=report.rules_version,
                    report_json=report.model_dump_json(),
                )
            )
            row.session_id = sess.id
        s.commit()

    @router.post("", response_model=SimView)
    def start(body: SimStartIn, s: DB) -> SimView:
        if body.profile_id is not None and body.profile_id not in preset_ids():
            raise HTTPException(404, "unknown profile")
        seed = body.seed if body.seed is not None else int(time.time_ns() % 2**31)
        n = rules.SIM_FREE_N_OBS if body.mode == "free" else rules.SIM_N_DPS
        spec = picker(seed, body.symbol, n)
        bars, _ = market(spec.model_dump_json())
        rs = (
            load_ruleset(body.profile_id, account_size=body.account_size)
            if body.profile_id
            else None
        )
        run_id = new_id()
        st = new_state(run_id, spec, body.account_size, rs, mode=body.mode)
        st = mark_shown(st, _now_ms())
        row = SimulationRunRow(
            id=run_id,
            scenario_id=spec.scenario_id,
            profile_id=body.profile_id,
            account_size=body.account_size,
            status=st.status,
            data_origin=body.data_origin,
            state_json=st.model_dump_json(),
        )
        s.add(row)
        s.commit()
        return _view(row, st, bars)

    @router.get("/{run_id}", response_model=SimView)
    def view(run_id: str, s: DB, from_bar: FromBar = 0) -> SimView:
        row, st, bars, _ = load(s, run_id)
        shown = mark_shown(st, _now_ms())
        if shown is not st:
            save(s, row, shown, bars)
        return _view(row, shown, bars, from_bar)

    def _ended(st: SimState) -> None:
        if st.status != "active":
            raise HTTPException(409, "this simulation has ended")

    @router.post("/{run_id}/decide", response_model=SimView)
    def act(run_id: str, body: DecisionIn, s: DB, from_bar: FromBar = 0) -> SimView:
        row, st, bars, ctx = load(s, run_id)
        _ended(st)
        try:
            st = decide(st, bars, ctx, body, now_ms=_now_ms(), rs=_ruleset(st))
        except SimError as exc:
            raise HTTPException(400, str(exc)) from exc
        st = mark_shown(st, _now_ms())
        save(s, row, st, bars)
        return _view(row, st, bars, from_bar)

    @router.post("/{run_id}/advance", response_model=SimView)
    def step(run_id: str, body: AdvanceIn, s: DB, from_bar: FromBar = 0) -> SimView:
        row, st, bars, ctx = load(s, run_id)
        _ended(st)
        try:
            st = advance(st, bars, ctx, _ruleset(st), n=body.bars)
        except SimError as exc:
            raise HTTPException(400, str(exc)) from exc
        save(s, row, st, bars)
        return _view(row, st, bars, from_bar)

    def _act(
        s: Session,
        run_id: str,
        from_bar: int,
        f: Callable[[SimState, Bars, MarketContext], SimState],
    ) -> SimView:
        row, st, bars, ctx = load(s, run_id)
        _ended(st)
        try:
            st = f(st, bars, ctx)
        except SimError as exc:
            raise HTTPException(400, str(exc)) from exc
        save(s, row, st, bars)
        return _view(row, st, bars, from_bar)

    @router.post("/{run_id}/order", response_model=SimView)
    def order(run_id: str, body: OrderIn, s: DB, from_bar: FromBar = 0) -> SimView:
        return _act(s, run_id, from_bar, lambda st, b, c: place_order(st, b, c, body, _now_ms()))

    @router.post("/{run_id}/tpsl", response_model=SimView)
    def tpsl(run_id: str, body: TpSlIn, s: DB, from_bar: FromBar = 0) -> SimView:
        return _act(s, run_id, from_bar, lambda st, b, c: set_tpsl(st, b, c, body, _now_ms()))

    @router.post("/{run_id}/close", response_model=SimView)
    def close(run_id: str, body: CloseIn, s: DB, from_bar: FromBar = 0) -> SimView:
        return _act(
            s, run_id, from_bar, lambda st, b, c: close_position(st, b, c, body.pct, _now_ms())
        )

    @router.delete("/{run_id}/orders/{order_id}", response_model=SimView)
    def cancel(run_id: str, order_id: str, s: DB, from_bar: FromBar = 0) -> SimView:
        return _act(s, run_id, from_bar, lambda st, b, c: cancel_order(st, order_id))

    @router.patch("/{run_id}/orders/{order_id}", response_model=SimView)
    def modify(run_id: str, order_id: str, body: ModifyIn, s: DB, from_bar: FromBar = 0) -> SimView:
        return _act(s, run_id, from_bar, lambda st, b, c: modify_order(st, b, order_id, body))

    @router.post("/{run_id}/leverage", response_model=SimView)
    def leverage(run_id: str, body: LeverageIn, s: DB, from_bar: FromBar = 0) -> SimView:
        return _act(
            s, run_id, from_bar, lambda st, b, c: set_leverage(st, b, body.leverage, _ruleset(st))
        )

    @router.post("/{run_id}/end", response_model=SimView)
    def end(run_id: str, s: DB, from_bar: FromBar = 0) -> SimView:
        row, st, bars, _ = load(s, run_id)
        if st.status == "active":
            st = end_now(st, bars)
        save(s, row, st, bars)
        return _view(row, st, bars, from_bar)

    return router
