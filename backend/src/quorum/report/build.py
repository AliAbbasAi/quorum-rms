"""Assemble a Report from a CanonicalSession. Pure: no I/O."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from quorum import rules
from quorum.engine.behavioral.features import compute_features
from quorum.engine.behavioral.indices import compute_indices
from quorum.engine.context import build_context
from quorum.engine.systematic.metrics import compute_systematic
from quorum.schemas.canonical import CanonicalSession
from quorum.schemas.report import IngestionSummary, Report, ReportSource

SYNTHETIC_WARNING = "synthetic data: results describe generated trades, not a real trader"


def build_report(
    session: CanonicalSession,
    *,
    seed: int = rules.DEFAULT_SEED,
    warnings: Sequence[str] = (),
    ingestion: IngestionSummary | None = None,
    now: datetime | None = None,
) -> Report:
    ctx = build_context(session, seed=seed)
    behavioral = compute_features(ctx)
    indices = compute_indices(ctx, behavioral)
    systematic = compute_systematic(ctx)
    all_warnings = list(warnings)
    if session.data_origin == "synthetic":
        all_warnings.insert(0, SYNTHETIC_WARNING)
    return Report(
        session_id=session.session_id,
        generated_at=now or datetime.now(UTC),
        rules_version=rules.RULES_VERSION,
        schema_version=session.schema_version,
        data_origin=session.data_origin,
        source=ReportSource(
            kind=session.source.kind,
            preset=session.source.preset,
            filename=session.source.filename,
            sha256=session.source.sha256,
        ),
        capabilities=sorted(session.capabilities),
        n_trades=ctx.n,
        n_excluded_forced=ctx.n_forced,
        warnings=all_warnings,
        ingestion=ingestion,
        behavioral=behavioral,
        indices=indices,
        systematic=systematic,
    )
