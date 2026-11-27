"""Canonical trade/session contracts (SCHEMA.md §1-4).

Conventions: `realized_pnl` is NET of fees in quote currency; `fees` is a
positive cost; all datetimes are timezone-aware UTC.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from quorum.rules import SCHEMA_VERSION

FieldProv = Literal["reported", "derived", "missing"]
Side = Literal["long", "short"]
Outcome = Literal["win", "loss", "scratch"]
ExitReason = Literal["manual", "stop", "target", "liquidation", "forced_end", "unknown"]
Origin = Literal["observed", "derived", "simulated", "persona"]
InstrumentType = Literal["spot", "perp", "future", "cfd", "other"]

# Net PnL may disagree in sign with the raw price move only by up to the fees
# plus this fraction of notional (funding, rounding).
PNL_SIGN_TOLERANCE_FRAC = 0.002


def _require_aware(v: datetime | None) -> datetime | None:
    if v is not None and (v.tzinfo is None or v.utcoffset() is None):
        raise ValueError("datetime must be timezone-aware (UTC)")
    return v


def side_sign(side: Side) -> float:
    return 1.0 if side == "long" else -1.0


class CanonicalTrade(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    # identity
    trade_id: str
    origin: Origin = "observed"
    source_row: int | None = None
    is_forced_close: bool = False
    # instrument
    symbol: str
    instrument_type: InstrumentType = "other"
    # position
    side: Side
    opened_at: datetime
    closed_at: datetime
    entry_price: float = Field(gt=0)
    exit_price: float = Field(gt=0)
    quantity: float = Field(gt=0)
    notional: float = Field(gt=0)
    leverage: float | None = Field(default=None, gt=0)
    # outcome
    fees: float | None = Field(default=None, ge=0)
    realized_pnl: float | None = None
    pnl_source: Literal["reported", "derived"] = "derived"
    outcome: Outcome
    # plan
    stop_price: float | None = Field(default=None, gt=0)
    target_price: float | None = Field(default=None, gt=0)
    risk_amount: float | None = Field(default=None, gt=0)
    r_multiple: float | None = None
    equity_at_open: float | None = Field(default=None, gt=0)
    # scale-ins
    adds_count: int | None = Field(default=None, ge=0)
    adds_underwater: int | None = Field(default=None, ge=0)
    first_entry_price: float | None = Field(default=None, gt=0)
    # post-path (simulator or candle-joined journals, D-028)
    funding: float | None = (
        None  # D-032: funding received (+) / paid (-) while open; in realized_pnl
    )
    mfe_pct: float | None = Field(default=None, ge=0)  # best excursion while open, % of entry
    post_exit_move_pct: float | None = None  # best move in the trade's direction after exit, %
    # journal extras
    setup_tag: str | None = None
    planned_entry_time: datetime | None = None
    notes: str | None = None
    # links
    entry_decision_id: str | None = None
    exit_decision_id: str | None = None
    exit_reason: ExitReason = "unknown"
    # provenance
    field_provenance: dict[str, FieldProv] = Field(default_factory=dict)

    @field_validator("symbol")
    @classmethod
    def _norm_symbol(cls, v: str) -> str:
        v = v.strip().upper()
        if not v:
            raise ValueError("symbol is empty")
        return v

    @field_validator("opened_at", "closed_at", "planned_entry_time")
    @classmethod
    def _aware(cls, v: datetime | None) -> datetime | None:
        return _require_aware(v)

    @model_validator(mode="after")
    def _checks(self) -> Self:
        if self.closed_at < self.opened_at:
            raise ValueError("closed_at < opened_at")
        if self.r_multiple is not None and self.stop_price is None:
            raise ValueError("r_multiple requires stop_price")
        if self.adds_underwater is not None and (
            self.adds_count is None or self.adds_underwater > self.adds_count
        ):
            raise ValueError("adds_underwater must be <= adds_count")
        if self.realized_pnl is not None:
            slack = (self.fees or 0.0) + PNL_SIGN_TOLERANCE_FRAC * self.notional
            gross = self.gross_pnl
            if (gross > slack and self.realized_pnl < -slack) or (
                gross < -slack and self.realized_pnl > slack
            ):
                raise ValueError("realized_pnl sign inconsistent with side/prices/fees")
        return self

    @property
    def gross_pnl(self) -> float:
        return side_sign(self.side) * (self.exit_price - self.entry_price) * self.quantity

    @property
    def net_pnl(self) -> float:
        """Net PnL: reported if available, else derived from prices and fees."""
        if self.realized_pnl is not None:
            return self.realized_pnl
        return self.gross_pnl - (self.fees or 0.0)

    @property
    def hold_seconds(self) -> float:
        return (self.closed_at - self.opened_at).total_seconds()


class SourceInfo(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    kind: Literal["csv", "sim"]
    preset: str | None = None
    filename: str | None = None
    sha256: str


class AccountInfo(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    starting_balance: float | None = Field(default=None, gt=0)
    currency: str = "USDT"
    balance_provenance: Literal["reported", "user_input", "missing"] = "missing"


class PositionState(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    side: Side | None = None
    qty: float = 0.0
    avg_entry: float | None = None
    unrealized_pct: float = 0.0
    bars_held: int = 0
    stop: float | None = None  # D-038: current stop before the decision


class StreakState(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    losses: int = 0
    wins: int = 0


class LastOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    type: Outcome | None = None
    dps_ago: int | None = None


class StateBefore(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    position: PositionState = Field(default_factory=PositionState)
    equity: float
    streak: StreakState = Field(default_factory=StreakState)
    last_outcome: LastOutcome = Field(default_factory=LastOutcome)


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    reason_tag: str | None = None
    confidence_1to5: int | None = Field(default=None, ge=1, le=5)
    planned_stop: float | None = None
    planned_target: float | None = None


class DecisionContext(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    setup_quality: float | None = Field(default=None, ge=0, le=1)
    volatility_regime: str | None = None
    snapshot_hash: str | None = None
    # Simulator context (D-028), never sent to the client while a session runs:
    atr: float | None = Field(default=None, gt=0)  # ATR(14) at the decision point
    move_atr: float | None = None  # signed close-to-close move over the last 8 bars, in ATR
    adverse_atr: float | None = None  # move against the open position over the last 4 bars
    recovery_atr: float | None = None  # best move for the position in the next 8 bars (post)


class Execution(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    fill_price: float | None = None
    fee: float | None = None
    result: Literal["filled", "rejected", "liquidated"] | None = None
    reject_reason: str | None = None
    # D-032: price the order referenced (last close / trigger) and the slippage paid, kept apart
    reference_price: float | None = None
    slippage: float | None = None  # price units, adverse (>= 0)
    order_id: str | None = None


STOP_ATR_OPTIONS: tuple[float, ...] = (0.5, 1.0, 2.0, 3.0)

Action = Literal[
    "ENTER_LONG", "ENTER_SHORT", "ADD", "REDUCE", "EXIT", "MOVE_STOP", "HOLD", "STAND_ASIDE"
]


class DecisionEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    event_id: str
    session_id: str
    seq: int = Field(ge=0)
    origin: Origin
    scenario_id: str | None = None
    dp_index: int | None = None
    is_practice: bool = False
    trigger: Literal["scheduled", "post_outcome", "user_initiated"]
    as_of: datetime
    wall_clock_at: datetime | None = None
    decision_latency_ms: int | None = Field(default=None, ge=0)
    action: Action
    symbol: str
    size_pct_equity: Literal[25, 50, 100, 200, 400] | None = None
    stop_atr_mult: float | None = None  # one of STOP_ATR_OPTIONS
    target_r: Literal[1, 2, 3] | None = None
    reduce_fraction: Literal[25, 50, 75] | None = None
    intent: Intent = Field(default_factory=Intent)
    state_before: StateBefore
    context: DecisionContext = Field(default_factory=DecisionContext)
    execution: Execution = Field(default_factory=Execution)
    field_provenance: dict[str, FieldProv] = Field(default_factory=dict)

    @field_validator("as_of", "wall_clock_at")
    @classmethod
    def _aware(cls, v: datetime | None) -> datetime | None:
        return _require_aware(v)

    @model_validator(mode="after")
    def _target_needs_stop(self) -> Self:
        if self.stop_atr_mult is not None and self.stop_atr_mult not in STOP_ATR_OPTIONS:
            raise ValueError(f"stop_atr_mult must be one of {STOP_ATR_OPTIONS}")
        if self.target_r is not None and self.stop_atr_mult is None:
            raise ValueError("target_r requires a stop")
        return self


Capability = Literal[
    "trades",
    "fees",
    "stops",
    "equity",
    "scale_ins",
    "setup_tags",
    "planned_entries",
    "non_trade_decisions",
    "market_context",
    "latency",
    "post_path",
]


class CanonicalSession(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    session_id: str
    user_id: str = "local"
    mode: Literal["journal", "simulation"]
    source: SourceInfo
    account: AccountInfo = Field(default_factory=AccountInfo)
    capabilities: set[Capability] = Field(default_factory=set)
    trades: list[CanonicalTrade]
    decisions: list[DecisionEvent] = Field(default_factory=list)
    data_origin: Literal["real", "synthetic"] = "real"
    created_at: datetime
    schema_version: str = SCHEMA_VERSION

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        ids = [t.trade_id for t in self.trades]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate trade_id in session")
        return self
