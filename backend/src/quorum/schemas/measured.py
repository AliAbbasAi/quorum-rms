"""`Measured`: the only way a number leaves the backend (SCHEMA.md §5)."""

from __future__ import annotations

import math
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Kind = Literal["index", "score", "metric", "observed_finding", "model_prediction"]
Provenance = Literal[
    "literature", "engineering_rule", "synthetic_dev", "empirical_model", "observed_finding"
]
Status = Literal["computed", "insufficient_data", "not_computable"]
Strength = Literal["strong", "moderate", "weak", "insufficient"]
DataOrigin = Literal["real", "synthetic"]


class CI95(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, json_schema_serialization_defaults_required=True
    )

    low: float
    high: float
    method: Literal["wilson", "bootstrap"]
    seed: int | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if not (math.isfinite(self.low) and math.isfinite(self.high)):
            raise ValueError("CI bounds must be finite")
        if self.low > self.high:
            raise ValueError("CI low > high")
        return self


class Measured(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, json_schema_serialization_defaults_required=True
    )

    value: float | None
    unit: str
    kind: Kind
    provenance: Provenance
    status: Status
    reason: str | None = None
    n_obs: int = Field(ge=0)
    evidence_strength: Strength
    ci95: CI95 | None = None
    evidence_refs: list[str] = Field(default_factory=list)
    rules_version: str
    data_origin: DataOrigin

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.status == "computed":
            if self.value is None or not math.isfinite(self.value):
                raise ValueError("computed Measured needs a finite value")
            if self.evidence_strength == "insufficient":
                raise ValueError("computed Measured cannot have insufficient evidence")
        else:
            if self.value is not None:
                raise ValueError(f"{self.status} Measured must have value=None")
            if not self.reason:
                raise ValueError(f"{self.status} Measured needs a reason")
            if self.evidence_strength != "insufficient":
                raise ValueError("non-computed Measured must be evidence_strength=insufficient")
        return self
