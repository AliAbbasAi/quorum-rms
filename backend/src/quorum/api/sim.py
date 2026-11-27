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
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from quorum import rules
from quorum.api.accounts import active_run, append_ledger, balance, create_account, ms_to_dt, utc
from quorum.api.sim_market import BinanceMarket, SimMarket
from quorum.db.models import (
    LedgerRow,
    ReportRow,
    SessionEventRow,
    SessionRow,
    SimulationRunRow,
    TradingAccountRow,
    new_id,
    utcnow,
)
from quorum.db.session import Database
from quorum.engine.prop.ruleset import load_ruleset, preset_ids
from quorum.market.bars import INTERVAL_MS, Bars
from quorum.market.timeframes import TIMEFRAMES, aggregate
from quorum.report.build import build_report
from quorum.schemas.prop import RuleSet
from quorum.schemas.report import IngestionSummary
from quorum.sim.engine import (
    DecisionIn,
    RiskLimits,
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
    OrderPreview,
    OrderRejectedError,
    TpSlIn,
    advance,
    cancel_order,
    close_position,
    liquidation_price,
    max_leverage,
    modify_order,
    place_order,
    preview_order,
    set_leverage,
    set_tpsl,
    trades_today,
)
from quorum.sim.scenario import MarketContext, ScenarioSpec, build_context_for

WEEK_MS = 7 * 24 * 3600 * 1000
ANCHOR_MS = int(datetime(2001, 1, 1, tzinfo=UTC).timestamp() * 1000)  # a Monday
SIM_PRESET = "simulator"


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
    # Backtesting (D-031): start point (None = random), replay window, date display
    start: datetime | None = None
    window_days: int = Field(default=rules.BT_WINDOW_DAYS, ge=1, le=rules.BT_MAX_WINDOW_DAYS)
    dates: Literal["shown", "hidden"] | None = None  # default: shown (free), hidden (guided)
    # STE-1 (D-032): trade on a persistent account; without one, a new account of
    # `account_size` is opened for this session
    account_id: str | None = None
    slippage: float = Field(default=rules.SIM_SLIPPAGE, ge=0, le=0.005)
    risk_limits: RiskLimits | None = None  # D-033 practice limits


class RiskStatusOut(BaseModel):
    """Practice limits and how much of each is used (D-033)."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    max_positions: int  # one-way mode: always 1
    max_notional: float | None
    notional_used: float
    max_trades_per_day: int | None
    trades_today: int
    max_risk_pct: float | None


class DataStatusOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    source: str
    mode: str
    funding: Literal["available", "unavailable"]
    price_basis: str


class LedgerLineOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    kind: str
    amount: float
    balance_after: float
    ref: str | None
    event_time: datetime | None


class UiEventIn(BaseModel):
    """Interface events worth keeping for research (SIM_SPEC / STE §11.1); whitelisted."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    type: Literal[
        "replay_played",
        "replay_paused",
        "timeframe_changed",
        "order_ticket_opened",
        "drawing_added",
    ]
    detail: str | None = Field(default=None, max_length=40)  # e.g. the timeframe chosen


class OrderRecordOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str
    client_order_id: str | None
    side: Literal["buy", "sell"]
    type: Literal["market", "limit", "stop_market"]
    qty: float
    price: float | None
    reduce_only: bool
    status: Literal["NEW", "ACCEPTED", "FILLED", "CANCELLED", "REJECTED", "EXPIRED"]
    history: list[dict[str, object]]


class SessionEventOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    seq: int
    event_type: str
    event_time: datetime | None
    ingested_at: datetime
    schema_version: int
    payload: dict[str, object]


class AdvanceIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    # playback sends up to BT_MAX_STEP minutes per tick; "next candle" on 4h / 1D needs a day
    bars: int = Field(default=1, ge=1, le=1440)


class JumpIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    to: Literal["day", "asia", "london", "new_york"]


class Candle(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    time: int  # shifted epoch seconds (bar open)
    open: float
    high: float
    low: float
    close: float
    volume: float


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


class PositionFillOut(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    time: int  # shifted epoch seconds of the candle that holds the fill
    effect: Literal["open", "add", "reduce", "close"]
    qty: float
    price: float
    fee: float
    realized: float | None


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
    opened_time: int  # shifted epoch seconds of the bar the position opened on
    realized: float  # P&L already taken by partial closes, after their fees
    fills: list[PositionFillOut]  # CHART_SPEC §4: open, adds and cuts, oldest first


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
    # D-033 buffers: how far equity is from each floor now (USDT and % of account size)
    daily_buffer: float | None
    daily_buffer_pct: float | None
    max_loss_buffer: float | None
    max_loss_buffer_pct: float | None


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
    # guided: base candles from index `first_index`; free: the last `tail` candles of `tf`
    candles: list[Candle]
    first_index: int
    tf: str
    replay_time: int  # shifted epoch seconds of "now" in the replay
    dates_hidden: bool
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
    account_id: str | None
    risk: RiskStatusOut | None  # free play only
    data: DataStatusOut


# --- helpers ---------------------------------------------------------------------------


def shift_ms(spec: ScenarioSpec) -> int:
    """Whole weeks between the real start and the display anchor (keeps weekday and time);
    0 when dates are shown (D-031)."""
    if not spec.dates_hidden:
        return 0
    return ((spec.start_ms - ANCHOR_MS) // WEEK_MS) * WEEK_MS


def _candle(b: Bars, i: int, sh: int) -> Candle:
    return Candle(
        time=(int(b.open_time[i]) - sh) // 1000,
        open=float(b.open[i]),
        high=float(b.high[i]),
        low=float(b.low[i]),
        close=float(b.close[i]),
        volume=float(b.volume[i]),
    )


def chart_candles(
    st: SimState,
    bars: Bars,
    market: SimMarket,
    tf: str,
    limit: int,
    before_ms: int | None = None,
) -> list[Candle]:
    """Candles of `tf` up to the replay minute (never later, B04): the live part is built from the
    engine's 1m candles (partial last candle, B02), older ones come from history (B01, B05)."""
    sh = shift_ms(st.spec)
    last = min(st.bar, st.spec.last_trade_bar)
    live = aggregate(bars.slice(0, last + 1), tf)
    if before_ms is not None:
        live = live.between(0, before_ms)
    out = [_candle(live, i, sh) for i in range(max(0, len(live) - limit), len(live))]
    need = limit - len(out)
    first_live = int(bars.open_time[0])
    upto = first_live if before_ms is None else min(first_live, before_ms)
    floor = st.spec.replay_start_ms - st.spec.history_days * INTERVAL_MS["1d"]
    if need > 0 and st.spec.history_days > 0 and upto > floor:
        lo = max(floor, upto - need * INTERVAL_MS[tf])
        try:
            h = market.history(st.spec.symbol, tf, lo, upto)
        except Exception:  # history is a convenience: the replay works without it
            h = None
        if h is not None and len(h):
            out = [_candle(h, i, sh) for i in range(max(0, len(h) - need), len(h))] + out
    return out


def _buffers(
    daily: float | None, max_loss: float | None, eq: float, size: float
) -> dict[str, float | None]:
    def b(floor: float | None) -> tuple[float | None, float | None]:
        if floor is None:
            return None, None
        return eq - floor, 100 * (eq - floor) / size

    d, dp = b(daily)
    m, mp = b(max_loss)
    return {
        "daily_buffer": d,
        "daily_buffer_pct": dp,
        "max_loss_buffer": m,
        "max_loss_buffer_pct": mp,
    }


def _ruleset(st: SimState) -> RuleSet | None:
    return load_ruleset(st.profile_id, account_size=st.account_size) if st.profile_id else None


def _view(
    row: SimulationRunRow,
    st: SimState,
    bars: Bars,
    from_bar: int = 0,
    market: SimMarket | None = None,
    tf: str | None = None,
    tail: int = 300,
    funding_available: bool = False,
) -> SimView:
    sh = shift_ms(st.spec)
    last = min(st.bar, st.spec.last_trade_bar)
    first = max(0, min(from_bar, last))
    free = st.mode == "free"
    tf = tf if (free and tf) else st.spec.interval
    step = INTERVAL_MS[tf]

    def ts(ms: int) -> int:
        if free:  # markers sit on the candle of the viewed timeframe that holds them
            ms = (ms // step) * step
        return (ms - sh) // 1000

    if free and market is not None:
        candles = chart_candles(st, bars, market, tf, tail)
        first = 0
    else:
        candles = [_candle(bars, i, sh) for i in range(first, last + 1)]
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
            **_buffers(
                st.live.floors.daily_floor,
                st.live.floors.max_loss_floor,
                equity(st, price),
                st.account_size,
            ),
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
        tf=tf,
        replay_time=(int(bars.close_time[last]) + 1 - sh) // 1000,
        dates_hidden=st.spec.dates_hidden,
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
            opened_time=ts(
                pos.opened_ms if pos.opened_ms is not None else int(bars.open_time[pos.opened_bar])
            ),
            realized=sum(f.realized or 0.0 for f in pos.fills),
            fills=[
                PositionFillOut(
                    time=ts(f.ms),
                    effect=f.effect,
                    qty=f.qty,
                    price=f.price,
                    fee=f.fee,
                    realized=f.realized,
                )
                for f in pos.fills
            ],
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
        account_id=row.account_id,
        risk=RiskStatusOut(
            max_positions=1,
            max_notional=st.risk_limits.max_notional,
            notional_used=pos.qty * price if pos else 0.0,
            max_trades_per_day=st.risk_limits.max_trades_per_day,
            trades_today=trades_today(st),
            max_risk_pct=st.risk_limits.max_risk_pct,
        )
        if st.mode == "free"
        else None,
        data=DataStatusOut(
            source="Binance USD-M public candles (cached locally)",
            mode="replay" if st.mode == "free" else "guided replay",
            funding="available" if funding_available else "unavailable",
            price_basis="last traded price (mark price is not in the data)",
        ),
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


def _now_ms() -> int:
    return int(time.time() * 1000)


# --- router -------------------------------------------------------------------------------


class ViewOpts(BaseModel):
    """How a response should show the chart (query parameters on every simulator route)."""

    from_bar: int = 0
    tf: str = "15m"
    tail: int = 300


def view_opts(
    from_bar: Annotated[int, Query(ge=0, description="guided: return candles from this index")] = 0,
    tf: Annotated[str, Query(description="free play: timeframe of the candles returned")] = "15m",
    tail: Annotated[int, Query(ge=1, le=2000, description="free play: how many candles")] = 300,
) -> ViewOpts:
    if tf not in TIMEFRAMES:
        raise HTTPException(422, f"timeframe must be one of {', '.join(TIMEFRAMES)}")
    return ViewOpts(from_bar=from_bar, tf=tf, tail=tail)


Opts = Annotated[ViewOpts, Depends(view_opts)]
SESSION_OPENS = {"asia": 0, "london": 7, "new_york": 13}  # UTC hours (rules.py S13 sessions)
DATES_SHOWN_NOTE = (
    "Backtest replay with real dates shown: the trader could have known what happened next "
    "in this period."
)


def sim_router(mkt: SimMarket | None = None) -> APIRouter:
    router = APIRouter(prefix="/api/sim", tags=["simulator"])
    source: SimMarket = mkt or BinanceMarket()

    @lru_cache(maxsize=16)
    def market(spec_json: str) -> tuple[Bars, MarketContext]:
        spec = ScenarioSpec.model_validate_json(spec_json)
        try:
            bars = source.bars(spec)
        except Exception as exc:  # network or cache failure
            raise HTTPException(503, f"market data unavailable: {exc}") from exc
        if len(bars) < spec.total_bars or int(bars.open_time[0]) != spec.start_ms:
            raise HTTPException(503, "market data for this window is incomplete")
        bars = bars.slice(0, spec.total_bars)
        return bars, build_context_for(spec, bars)

    @lru_cache(maxsize=16)
    def funding(spec_json: str) -> dict[int, float]:
        spec = ScenarioSpec.model_validate_json(spec_json)
        try:
            return source.funding(spec.symbol, spec.start_ms, spec.end_ms)
        except Exception:  # funding is optional data: the replay works without it
            return {}

    def rates(st: SimState) -> dict[int, float]:
        return funding(st.spec.model_dump_json()) if st.mode == "free" else {}

    def drain(s: Session, row: SimulationRunRow, st: SimState) -> None:
        """Append the engine's queued events and ledger entries (same transaction as the state)."""
        seq = s.scalar(
            select(func.max(SessionEventRow.seq)).where(SessionEventRow.run_id == row.id)
        )
        n = int(seq) if seq is not None else 0
        for e in st.outbox_events:
            n += 1
            s.add(
                SessionEventRow(
                    run_id=row.id,
                    account_id=row.account_id,
                    seq=n,
                    event_type=e.type,
                    event_time=ms_to_dt(e.at_ms),
                    payload_json=json.dumps(e.payload, default=str),
                )
            )
        if row.account_id:
            for led in st.outbox_ledger:
                append_ledger(
                    s,
                    row.account_id,
                    led.kind,
                    led.amount,
                    run_id=row.id,
                    ref=led.ref,
                    event_time=ms_to_dt(led.at_ms),
                )
        st.outbox_events = []
        st.outbox_ledger = []

    def record(
        s: Session, row: SimulationRunRow, type_: str, at_ms: int, payload: dict[str, object]
    ) -> None:
        seq = s.scalar(
            select(func.max(SessionEventRow.seq)).where(SessionEventRow.run_id == row.id)
        )
        s.add(
            SessionEventRow(
                run_id=row.id,
                account_id=row.account_id,
                seq=(int(seq) if seq is not None else 0) + 1,
                event_type=type_,
                event_time=ms_to_dt(at_ms),
                payload_json=json.dumps(payload, default=str),
            )
        )

    def load(s: Session, run_id: str) -> tuple[SimulationRunRow, SimState, Bars, MarketContext]:
        row = s.get(SimulationRunRow, run_id)
        if row is None:
            raise HTTPException(404, "simulation not found")
        st = SimState.model_validate_json(row.state_json)
        bars, ctx = market(st.spec.model_dump_json())
        return row, st, bars, ctx

    def show(row: SimulationRunRow, st: SimState, bars: Bars, o: ViewOpts) -> SimView:
        return _view(row, st, bars, o.from_bar, source, o.tf, o.tail, bool(rates(st)))

    def save(s: Session, row: SimulationRunRow, st: SimState, bars: Bars) -> None:
        drain(s, row, st)
        row.state_json = st.model_dump_json()
        row.status = st.status
        row.updated_at = utcnow()
        if st.status != "active" and row.session_id is None:
            canonical = finalize(st, bars, data_origin=row.data_origin)  # type: ignore[arg-type]
            n = len(canonical.trades)
            summary = IngestionSummary(preset=SIM_PRESET, n_rows=n, n_valid_rows=n)
            notes = [DATES_SHOWN_NOTE] if st.mode == "free" and not st.spec.dates_hidden else []
            sess = SessionRow(
                id=st.run_id,
                upload_id=None,
                preset=SIM_PRESET,
                mapping_json=None,
                starting_balance=st.account_size,
                data_origin=row.data_origin,
                session_json=canonical.model_dump_json(),
                ingestion_json=json.dumps(
                    {"summary": summary.model_dump(mode="json"), "warnings": notes}
                ),
            )
            s.add(sess)
            s.flush()
            report = build_report(canonical, warnings=notes, ingestion=summary)
            s.add(
                ReportRow(
                    session_id=sess.id,
                    rules_version=report.rules_version,
                    report_json=report.model_dump_json(),
                )
            )
            row.session_id = sess.id
            record(s, row, "session_ended", st.now_ms, {"status": st.status, "trades": n})
            if st.status == "breached" and row.account_id and st.profile_id:
                acc = s.get(TradingAccountRow, row.account_id)
                if acc is not None:
                    acc.status = "breached"
        s.commit()

    @router.post("", response_model=SimView)
    def start(body: SimStartIn, s: DB, o: Opts) -> SimView:
        if body.profile_id is not None and body.profile_id not in preset_ids():
            raise HTTPException(404, "unknown profile")
        seed = body.seed if body.seed is not None else int(time.time_ns() % 2**31)
        start_ms = None
        if body.start is not None and body.mode == "free":
            at = body.start if body.start.tzinfo else body.start.replace(tzinfo=UTC)
            start_ms = int(at.timestamp() * 1000)
            first = datetime.fromisoformat(rules.BT_EARLIEST_START).replace(tzinfo=UTC)
            earliest = int(first.timestamp() * 1000)
            latest = _now_ms() - (body.window_days + 1) * INTERVAL_MS["1d"]
            if not earliest <= start_ms <= latest:
                raise HTTPException(
                    400,
                    f"choose a start between {rules.BT_EARLIEST_START} and "
                    f"{body.window_days + 1} days ago",
                )
        hidden = (body.dates or ("shown" if body.mode == "free" else "hidden")) == "hidden"
        try:
            spec = source.pick(seed, body.mode, body.symbol, start_ms, body.window_days, hidden)
        except OSError as exc:
            raise HTTPException(503, f"market data unavailable: {exc}") from exc
        bars, _ = market(spec.model_dump_json())
        if body.account_id is not None:
            acc = s.get(TradingAccountRow, body.account_id)
            if acc is None:
                raise HTTPException(404, "account not found")
            if acc.status != "active":
                raise HTTPException(409, f"this account is {acc.status}: reset it first")
            if active_run(s, acc.id) is not None:
                raise HTTPException(409, "this account already has a running session")
            size = balance(s, acc.id)
            if size <= 0:
                raise HTTPException(409, "this account has no balance left: reset it first")
        else:
            acc = create_account(s, "Session account", body.account_size)
            size = body.account_size
        rs = load_ruleset(body.profile_id, account_size=size) if body.profile_id else None
        run_id = new_id()
        slip = body.slippage if body.mode == "free" else 0.0
        st = new_state(run_id, spec, size, rs, mode=body.mode, slippage=slip)
        if body.risk_limits is not None and body.mode == "free":
            st = st.model_copy(update={"risk_limits": body.risk_limits})
        st = mark_shown(st, _now_ms())
        row = SimulationRunRow(
            id=run_id,
            scenario_id=spec.scenario_id,
            profile_id=body.profile_id,
            account_size=size,
            status=st.status,
            data_origin=body.data_origin,
            state_json=st.model_dump_json(),
            account_id=acc.id,
        )
        s.add(row)
        s.flush()
        record(
            s,
            row,
            "session_started",
            int(bars.close_time[st.bar]),
            {
                "mode": body.mode,
                "symbol": spec.symbol,
                "scenario_id": spec.scenario_id,
                "dataset": f"binance-usdm-klines-{spec.interval}",
                "replay_start_ms": spec.replay_start_ms,
                "dates_hidden": spec.dates_hidden,
                "account_size": size,
                "profile_id": body.profile_id,
                "slippage": slip,
                "risk_limits": body.risk_limits.model_dump() if body.risk_limits else None,
                "rules_version": rules.RULES_VERSION,
            },
        )
        s.commit()
        return show(row, st, bars, o)

    @router.get("/preview", response_model=list[Candle])
    def preview(
        symbol: Annotated[Literal["BTCUSDT", "ETHUSDT"], Query()] = "BTCUSDT",
        tf: Annotated[Literal["4h", "1d"], Query()] = "1d",
        window_days: Annotated[
            int, Query(ge=1, le=rules.BT_MAX_WINDOW_DAYS)
        ] = rules.BT_WINDOW_DAYS,
    ) -> list[Candle]:
        """Candles from the earliest allowed start to the latest one, for picking the replay start
        by clicking on a chart (SIM_SPEC_V2 §1). Real dates: this is the setup screen."""
        first = datetime.fromisoformat(rules.BT_EARLIEST_START).replace(tzinfo=UTC)
        lo = int(first.timestamp() * 1000)
        hi = _now_ms() - (window_days + 1) * INTERVAL_MS["1d"]
        try:
            h = source.history(symbol, tf, lo, hi)
        except Exception as exc:  # network or cache failure
            raise HTTPException(503, f"market data unavailable: {exc}") from exc
        return [_candle(h, i, 0) for i in range(len(h))]

    @router.get("/{run_id}", response_model=SimView)
    def view(run_id: str, s: DB, o: Opts) -> SimView:
        row, st, bars, _ = load(s, run_id)
        shown = mark_shown(st, _now_ms())
        if shown is not st:
            save(s, row, shown, bars)
        return show(row, shown, bars, o)

    @router.get("/{run_id}/candles", response_model=list[Candle])
    def candles(
        run_id: str,
        s: DB,
        tf: Annotated[str, Query()] = "15m",
        before: Annotated[int | None, Query(description="shifted epoch seconds")] = None,
        limit: Annotated[int, Query(ge=1, le=2000)] = 500,
    ) -> list[Candle]:
        """Older candles for scrolling back (B05); never anything after the replay minute."""
        if tf not in TIMEFRAMES:
            raise HTTPException(422, f"timeframe must be one of {', '.join(TIMEFRAMES)}")
        _, st, bars, _ = load(s, run_id)
        real = None if before is None else before * 1000 + shift_ms(st.spec)
        return chart_candles(st, bars, source, tf, limit, real)

    def _ended(st: SimState) -> None:
        if st.status != "active":
            raise HTTPException(409, "this simulation has ended")

    @router.post("/{run_id}/decide", response_model=SimView)
    def act(run_id: str, body: DecisionIn, s: DB, o: Opts) -> SimView:
        row, st, bars, ctx = load(s, run_id)
        _ended(st)
        try:
            st = decide(st, bars, ctx, body, now_ms=_now_ms(), rs=_ruleset(st))
        except SimError as exc:
            raise HTTPException(400, str(exc)) from exc
        st = mark_shown(st, _now_ms())
        save(s, row, st, bars)
        return show(row, st, bars, o)

    def _act(
        s: Session,
        run_id: str,
        o: ViewOpts,
        f: Callable[[SimState, Bars, MarketContext], SimState],
    ) -> SimView:
        row, st, bars, ctx = load(s, run_id)
        _ended(st)
        try:
            st = f(st, bars, ctx)
        except OrderRejectedError as exc:  # keep the REJECTED record, then report it
            save(s, row, exc.state, bars)
            raise HTTPException(400, str(exc)) from exc
        except SimError as exc:
            raise HTTPException(400, str(exc)) from exc
        save(s, row, st, bars)
        return show(row, st, bars, o)

    @router.post("/{run_id}/advance", response_model=SimView)
    def step(run_id: str, body: AdvanceIn, s: DB, o: Opts) -> SimView:
        return _act(
            s, run_id, o, lambda st, b, c: advance(st, b, c, _ruleset(st), body.bars, rates(st))
        )

    @router.post("/{run_id}/jump", response_model=SimView)
    def jump(run_id: str, body: JumpIn, s: DB, o: Opts) -> SimView:
        """Move to the next day or session open; every minute in between is checked (B07)."""

        def go(st: SimState, b: Bars, c: MarketContext) -> SimState:
            now = int(b.close_time[st.bar]) + 1  # open time of the next minute
            day = INTERVAL_MS["1d"]
            hour = SESSION_OPENS.get(body.to, 0) * 3_600_000
            target = (now - hour) // day * day + day + hour
            n = max(1, (target - now) // INTERVAL_MS[st.spec.interval])
            return advance(st, b, c, _ruleset(st), int(n), rates(st))

        return _act(s, run_id, o, go)

    @router.post("/{run_id}/order", response_model=SimView)
    def order(run_id: str, body: OrderIn, s: DB, o: Opts) -> SimView:
        return _act(s, run_id, o, lambda st, b, c: place_order(st, b, c, body, _now_ms()))

    @router.post("/{run_id}/tpsl", response_model=SimView)
    def tpsl(run_id: str, body: TpSlIn, s: DB, o: Opts) -> SimView:
        return _act(s, run_id, o, lambda st, b, c: set_tpsl(st, b, c, body, _now_ms()))

    @router.post("/{run_id}/close", response_model=SimView)
    def close(run_id: str, body: CloseIn, s: DB, o: Opts) -> SimView:
        return _act(s, run_id, o, lambda st, b, c: close_position(st, b, c, body.pct, _now_ms()))

    @router.delete("/{run_id}/orders/{order_id}", response_model=SimView)
    def cancel(run_id: str, order_id: str, s: DB, o: Opts) -> SimView:
        return _act(s, run_id, o, lambda st, b, c: cancel_order(st, order_id))

    @router.patch("/{run_id}/orders/{order_id}", response_model=SimView)
    def modify(run_id: str, order_id: str, body: ModifyIn, s: DB, o: Opts) -> SimView:
        return _act(s, run_id, o, lambda st, b, c: modify_order(st, b, order_id, body))

    @router.post("/{run_id}/leverage", response_model=SimView)
    def leverage(run_id: str, body: LeverageIn, s: DB, o: Opts) -> SimView:
        return _act(s, run_id, o, lambda st, b, c: set_leverage(st, b, body.leverage, _ruleset(st)))

    @router.get("/{run_id}/orders", response_model=list[OrderRecordOut])
    def orders(run_id: str, s: DB) -> list[OrderRecordOut]:
        _, st, _, _ = load(s, run_id)
        return [
            OrderRecordOut(
                id=r.id,
                client_order_id=r.client_order_id,
                side=r.side,
                type=r.type,
                qty=r.qty,
                price=r.price,
                reduce_only=r.reduce_only,
                status=r.status,
                history=[h.model_dump() for h in r.history],
            )
            for r in st.order_log
        ]

    @router.post("/{run_id}/order/preview", response_model=OrderPreview)
    def order_preview(run_id: str, body: OrderIn, s: DB) -> OrderPreview:
        """Dry run of an order on a copy of the session: nothing is stored (D-033)."""
        _, st, bars, ctx = load(s, run_id)
        _ended(st)
        return preview_order(st, bars, ctx, body)

    def hide(st: SimState) -> Callable[[datetime | None], datetime | None]:
        """Hidden-date sessions: shift stored real times like every other time shown (B09)."""
        sh = shift_ms(st.spec)

        def f(t: datetime | None) -> datetime | None:
            t = utc(t)  # stored as UTC; SQLite drops the zone
            if t is None or not sh:
                return t
            return datetime.fromtimestamp(t.timestamp() - sh / 1000, tz=UTC)

        return f

    def hide_payload(st: SimState, p: dict[str, object]) -> dict[str, object]:
        sh = shift_ms(st.spec)
        if not sh:
            return p
        out = {k: (v - sh if k.endswith("_ms") and isinstance(v, int) else v) for k, v in p.items()}
        if "scenario_id" in out:  # it names the real start date
            out["scenario_id"] = "hidden"
        return out

    @router.get("/{run_id}/ledger", response_model=list[LedgerLineOut])
    def run_ledger(run_id: str, s: DB) -> list[LedgerLineOut]:
        _, st, _, _ = load(s, run_id)
        ht = hide(st)
        rows = s.scalars(select(LedgerRow).where(LedgerRow.run_id == run_id).order_by(LedgerRow.id))
        return [
            LedgerLineOut(
                kind=e.kind,
                amount=e.amount,
                balance_after=e.balance_after,
                ref=e.ref,
                event_time=ht(e.event_time),
            )
            for e in rows
        ]

    @router.get("/{run_id}/events", response_model=list[SessionEventOut])
    def events(run_id: str, s: DB) -> list[SessionEventOut]:
        _, st, _, _ = load(s, run_id)
        ht = hide(st)
        rows = s.scalars(
            select(SessionEventRow)
            .where(SessionEventRow.run_id == run_id)
            .order_by(SessionEventRow.seq)
        )
        return [
            SessionEventOut(
                seq=e.seq,
                event_type=e.event_type,
                event_time=ht(e.event_time),
                ingested_at=utc(e.ingested_at) or e.ingested_at,
                schema_version=e.schema_version,
                payload=hide_payload(st, json.loads(e.payload_json)),
            )
            for e in rows
        ]

    @router.post("/{run_id}/ui-event", status_code=204)
    def ui_event(run_id: str, body: UiEventIn, s: DB) -> None:
        row, st, _, _ = load(s, run_id)
        record(s, row, body.type, st.now_ms or 0, {"detail": body.detail} if body.detail else {})
        s.commit()

    @router.post("/{run_id}/end", response_model=SimView)
    def end(run_id: str, s: DB, o: Opts) -> SimView:
        row, st, bars, _ = load(s, run_id)
        if st.status == "active":
            st = end_now(st, bars)
        save(s, row, st, bars)
        return show(row, st, bars, o)

    return router
