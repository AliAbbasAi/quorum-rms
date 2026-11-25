"""Prop-rule contracts (docs/PROP_RULES.md): rule sets in, PropResult out."""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from quorum.schemas.measured import Measured
from quorum.schemas.report import IngestionSummary

# --- rule set (input configuration) -----------------------------------------


class PhaseSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    profit_target_pct: float | None = Field(default=None, gt=0)  # None = no target (funded)
    min_trading_days: int = Field(default=0, ge=0)
    max_days: int | None = Field(default=None, gt=0)  # calendar days; None = unlimited


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_loss_pct: float | None = Field(default=None, gt=0)
    daily_loss_basis: Literal["start_of_day_balance", "start_of_day_equity", "initial_balance"] = (
        "start_of_day_balance"
    )
    max_loss_pct: float | None = Field(default=None, gt=0)
    max_loss_type: Literal["static", "trailing_eod", "trailing_intraday"] = "static"
    max_loss_lock_at_initial: bool = False
    consistency_max_day_share_pct: float | None = Field(default=None, gt=0, le=100)
    max_leverage: float | None = Field(default=None, gt=0)
    max_risk_per_trade_pct: float | None = Field(default=None, gt=0)
    weekend_holding: Literal["allowed", "forbidden"] = "allowed"


class RuleSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    display_name: str
    version: int = Field(ge=1)
    account_size: float = Field(gt=0)
    phases: list[PhaseSpec] = Field(min_length=1)
    limits: Limits
    day_boundary_tz: str = "UTC"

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
]


class Breach(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule: RuleName
    phase: str
    trade_id: str
    at: datetime | None  # None when the export has no timestamps
    value: Measured  # the loss (or share) reached, in the same unit as the limit
    limit: float  # whitelisted: the rule's configured limit
    unit: str


class PhaseProgress(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    status: Literal["passed", "failed", "in_progress", "not_started"]
    profit_pct: Measured | None = None
    target_pct: float | None = None  # whitelisted: configured target
    n_trading_days: int | None = None  # whitelisted count; None when the export has no dates
    n_trades: int = 0  # whitelisted count


class AttributedTrade(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trade_id: str
    pnl: Measured  # on the evaluation account
    flags: list[str]  # e.g. ["F01 fast re-entry after a loss", "F02 size step-up after a loss"]


class Attribution(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window: str
    trades: list[AttributedTrade]
    flagged_share_of_loss: Measured
    finding: str  # deterministic sentence built from the numbers above


class PassProbability(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p_pass: Measured
    p_incomplete: Measured
    p_fail_by_rule: dict[str, Measured]
    median_units_to_resolution: Measured
    method: str


class PropResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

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
    pass_probability: PassProbability | None = None
    notes: list[str] = Field(default_factory=list)
    data_origin: Literal["real", "synthetic"]
    rules_version: str
    session_id: str
    generated_at: datetime
    ingestion: IngestionSummary | None = None
