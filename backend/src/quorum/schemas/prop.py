"""Prop-rule contracts (docs/PROP_RULES.md): rule sets in, PropResult out."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from quorum.schemas.measured import Measured
from quorum.schemas.report import IngestionSummary

# --- rule set (input configuration) -----------------------------------------


class PhaseSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    name: str
    profit_target_pct: float | None = Field(default=None, gt=0)  # None = no target (funded)
    min_trading_days: int = Field(default=0, ge=0)
    max_days: int | None = Field(default=None, gt=0)  # calendar days; None = unlimited


class ProfitableDays(BaseModel):
    """At least `min_days` days with net closed profit >= `min_profit_pct` of the account
    size in each consecutive `window_days` window, starting from the first trade."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    min_days: int = Field(ge=1)
    window_days: int = Field(ge=1)
    min_profit_pct: float = Field(gt=0)
    mode: Literal["breach", "reward_condition"] = "breach"


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    # Daily loss. Floor = start-of-day anchor - pct x reference:
    #   initial_balance            reference = phase start; anchor = start-of-day balance (FTMO)
    #   start_of_day_balance       reference = anchor = start-of-day balance (Breakout)
    #   start_of_day_equity        same, equity snapshot (journal: balance)
    #   max_open_balance_equity    reference = anchor = max(open balance, open equity)
    #                              (FundingPips; journal: balance)
    daily_loss_pct: float | None = Field(default=None, gt=0)
    daily_loss_basis: Literal[
        "start_of_day_balance", "start_of_day_equity", "initial_balance", "max_open_balance_equity"
    ] = "start_of_day_balance"
    # Max loss. trailing_eod = high of start-of-day balances; trailing_intraday = high of closed
    # balance; trailing_equity = high of equity (journal: closed balance, flagged).
    max_loss_pct: float | None = Field(default=None, gt=0)
    max_loss_type: Literal["static", "trailing_eod", "trailing_intraday", "trailing_equity"] = (
        "static"
    )
    max_loss_lock_at_initial: bool = False  # trailing floor never rises above the phase start
    # Once the high reaches start x (1 + pct/100), the floor locks at the phase start for good.
    trailing_lock_after_profit_pct: float | None = Field(default=None, gt=0)
    consistency_max_day_share_pct: float | None = Field(default=None, gt=0, le=100)
    consistency_mode: Literal["breach", "pass_condition", "reward_condition"] = "breach"
    consistency_basis: Literal["total_profit", "positive_days_profit"] = "total_profit"
    profitable_days: ProfitableDays | None = None
    max_leverage: float | None = Field(default=None, gt=0)
    max_risk_per_trade_pct: float | None = Field(default=None, gt=0)
    weekend_holding: Literal["allowed", "forbidden"] = "allowed"
    # Rules that need live floating P&L or a calendar: evaluated only in the simulator (P4).
    max_open_risk_pct: float | None = Field(default=None, gt=0)  # combined floating loss
    inactivity_days: int | None = Field(default=None, gt=0)
    news_restricted: bool = False


class SourceRef(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    url: str
    covers: str
    accessed: str  # ISO date


class ProfileProvenance(BaseModel):
    """Where a firm-modelled profile came from (D-022). Firm name is a label, never logic."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    firm: str
    product: str
    notice: str
    verified_on: str  # ISO date
    status: Literal[
        "verified_official",
        "verified_official_but_ambiguous",
        "secondary_source_only",
        "unverified_benchmark",
        "superseded",
    ]
    sources: list[SourceRef] = Field(min_length=1)
    interpretations: list[str] = Field(
        default_factory=list
    )  # Quorum choices where sources are silent


class RuleSet(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str
    display_name: str
    version: int = Field(ge=1)
    account_size: float = Field(gt=0)
    phases: list[PhaseSpec] = Field(min_length=1)
    limits: Limits
    day_boundary_tz: str = "UTC"  # IANA zone of the daily reset (DST handled by the zone)
    daily_reset_time: str = Field(default="00:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    breach_op: Literal["lt", "le"] = "lt"  # lt: breach below the floor; le: at or below
    trading_day_counts: Literal["opened", "closed"] = "closed"  # what makes a trading day
    provenance: ProfileProvenance | None = None

    @model_validator(mode="after")
    def _only_last_phase_may_lack_target(self) -> Self:
        for p in self.phases[:-1]:
            if p.profit_target_pct is None:
                raise ValueError(f"phase {p.name!r} needs a profit target (only the last may not)")
        return self


# --- result (output) ----------------------------------------------------------

Status = Literal["passed", "failed", "incomplete"]
RuleName = Literal[
    "max_loss",
    "daily_loss",
    "max_risk_per_trade",
    "max_leverage",
    "weekend_holding",
    "max_days",
    "consistency",
    "profitable_days",
    "max_open_risk",  # simulator only (live floating loss)
]


class Breach(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    rule: RuleName
    phase: str
    trade_id: str
    at: datetime | None  # None when the export has no timestamps
    value: Measured  # the loss (or share) reached, in the same unit as the limit
    limit: float  # whitelisted: the rule's configured limit
    unit: str


class PhaseProgress(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    name: str
    status: Literal["passed", "failed", "in_progress", "not_started"]
    profit_pct: Measured | None = None
    target_pct: float | None = None  # whitelisted: configured target
    n_trading_days: int | None = None  # whitelisted count; None when the export has no dates
    n_trades: int = 0  # whitelisted count


class AttributedTrade(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    trade_id: str
    pnl: Measured  # on the evaluation account
    flags: list[str]  # e.g. ["F01 fast re-entry after a loss", "F02 size step-up after a loss"]


class Attribution(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    window: str
    trades: list[AttributedTrade]
    flagged_share_of_loss: Measured
    finding: str  # deterministic sentence built from the numbers above


class ConditionStatus(BaseModel):
    """A non-breach condition: needed to pass a phase, or only to request a reward."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    name: str
    kind: Literal["pass_condition", "reward_condition"]
    met: bool | None  # None = could not be evaluated on this data
    value: Measured | None = None
    limit: float | None = None  # whitelisted: configured threshold
    detail: str


class TimelinePoint(BaseModel):
    """One closed trade on the evaluation account, for the prop-check chart (D-024)."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    event: int
    trade_id: str
    at: datetime | None  # None when the export has no timestamps
    phase: str
    balance: float  # whitelisted chart series: deterministic replay output
    daily_floor: float | None
    max_loss_floor: float | None


class PassProbability(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    p_pass: Measured
    p_incomplete: Measured
    p_fail_by_rule: dict[str, Measured]
    median_units_to_resolution: Measured
    method: str


class PropResult(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    ruleset_id: str
    ruleset_display_name: str
    ruleset_version: int  # whitelisted: configuration identifier
    account_size: float  # whitelisted: user-chosen configuration input
    sizing: Literal["return_scaled", "raw_dollars"]
    status: Status
    phases: list[PhaseProgress]
    breach: Breach | None = None
    attribution: Attribution | None = None
    not_evaluable: dict[str, str] = Field(default_factory=dict)  # rule -> reason
    conditions: list[ConditionStatus] = Field(default_factory=list)
    timeline: list[TimelinePoint] = Field(default_factory=list)
    provenance: ProfileProvenance | None = None
    pass_probability: PassProbability | None = None
    notes: list[str] = Field(default_factory=list)
    data_origin: Literal["real", "synthetic"]
    rules_version: str
    session_id: str
    generated_at: datetime
    ingestion: IngestionSummary | None = None
