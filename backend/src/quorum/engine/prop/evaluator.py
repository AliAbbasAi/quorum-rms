"""Evaluate a session against a prop rule set -> PropResult (PROP_RULES.md §3-5)."""

from __future__ import annotations

from datetime import UTC, datetime

from quorum import rules
from quorum.engine.context import Context, build_context
from quorum.engine.prop.attribution import attribute
from quorum.engine.prop.core import replay
from quorum.engine.prop.montecarlo import pass_probability
from quorum.engine.prop.timeline import Sizing, Timeline, build_timeline
from quorum.schemas.canonical import CanonicalSession
from quorum.schemas.prop import Breach, PhaseProgress, PropResult, RuleSet
from quorum.schemas.report import IngestionSummary

JOURNAL_NOTE = (
    "Journal mode sees only closed-trade PnL: drawdown inside a trade is invisible, so this "
    "check is optimistic (a lower bound on breaches). A real account could have breached earlier."
)
UNVERIFIED_NOTE = (
    "Preset values are generic starting defaults, not verified against any firm (U-06)."
)
NO_CLOCK = "export has no timestamps, so trading days are unknown"

_UNITS = {
    "max_loss": "% of phase start balance",
    "daily_loss": "% of daily reference balance",
    "max_risk_per_trade": "% of equity at risk",
    "max_leverage": "x leverage",
    "weekend_holding": "flag",
    "max_days": "calendar days",
    "consistency": "% of phase profit from best day",
}


def not_evaluable(ctx: Context, rs: RuleSet, tl: Timeline) -> dict[str, str]:
    lim, out = rs.limits, {}
    if tl.days is None:
        if lim.daily_loss_pct is not None:
            out["daily_loss"] = NO_CLOCK
        if lim.consistency_max_day_share_pct is not None:
            out["consistency"] = NO_CLOCK
        if any(p.min_trading_days for p in rs.phases):
            out["min_trading_days"] = NO_CLOCK + "; a phase cannot be confirmed as passed"
        if any(p.max_days for p in rs.phases):
            out["max_days"] = NO_CLOCK
    if lim.max_risk_per_trade_pct is not None and not all(r is not None for r in tl.risk_pct):
        out["max_risk_per_trade"] = "needs stop prices and a starting balance"
    if lim.max_leverage is not None and not all(v is not None for v in tl.leverage):
        out["max_leverage"] = "leverage is not reported in this export"
    if lim.weekend_holding == "forbidden" and tl.weekend is None:
        out["weekend_holding"] = "needs open and close times"
    return out


def evaluate(
    session: CanonicalSession,
    rs: RuleSet,
    *,
    sizing: Sizing | None = None,
    seed: int = rules.DEFAULT_SEED,
    paths: int = rules.PROP_MC_PATHS,
    ingestion: IngestionSummary | None = None,
    now: datetime | None = None,
) -> PropResult:
    ctx = build_context(session, seed=seed)
    f = ctx.factory
    notes = [JOURNAL_NOTE, UNVERIFIED_NOTE]
    if sizing is None:
        sizing = "return_scaled" if ctx.has("equity") else "raw_dollars"
    if sizing == "return_scaled":
        notes.append(
            "Sizing: each trade's result as a % of your equity at the time is applied to the "
            "evaluation account."
        )
    else:
        notes.append(
            "Sizing: your PnL in currency is applied unchanged (no starting balance given, so "
            "results are not scaled to the account size)."
        )
    if session.data_origin == "synthetic":
        notes.insert(0, "synthetic data: results describe generated trades, not a real trader")

    tl = build_timeline(ctx, rs, sizing)
    out = replay(
        rs,
        tl.amounts,
        sizing == "return_scaled",
        days=tl.days,
        risk_pct=tl.risk_pct,
        leverage=tl.leverage,
        weekend=tl.weekend,
        record=True,
    )
    if "trailing_eod_approximated_per_trade" in out.flags:
        notes.append(
            "No timestamps: the end-of-day trailing drawdown is approximated by trailing the "
            "balance after every trade (stricter than the real rule)."
        )

    phases: list[PhaseProgress] = []
    for spec, st in zip(rs.phases, out.phases, strict=True):
        started = st.status != "not_started"
        phases.append(
            PhaseProgress(
                name=spec.name,
                status=st.status,
                profit_pct=f.observed(st.profit_pct, "% of phase start", n_obs=max(st.n_trades, 1))
                if started
                else None,
                target_pct=spec.profit_target_pct,
                n_trading_days=len(st.days) if tl.days is not None and started else None,
                n_trades=st.n_trades,
            )
        )

    breach = attribution = None
    if out.status == "failed" and out.rule and out.event is not None:
        t = tl.trades[out.event]
        breach = Breach(
            rule=out.rule,
            phase=rs.phases[out.phase_index].name,
            trade_id=t.trade_id,
            at=t.closed_at if ctx.clock_ok else None,
            value=f.observed(
                out.value_pct or 0.0, _UNITS[out.rule], n_obs=out.event + 1, refs=[t.trade_id]
            ),
            limit=out.limit_pct or 0.0,
            unit=_UNITS[out.rule],
        )
        attribution = attribute(ctx, tl, out.event, out.pnls)

    return PropResult(
        ruleset_id=rs.id,
        ruleset_display_name=rs.display_name,
        ruleset_version=rs.version,
        account_size=rs.account_size,
        sizing=sizing,
        status=out.status,
        phases=phases,
        breach=breach,
        attribution=attribution,
        not_evaluable=not_evaluable(ctx, rs, tl),
        pass_probability=pass_probability(rs, tl, f, seed=seed, paths=paths),
        notes=notes,
        data_origin=session.data_origin,
        rules_version=rules.RULES_VERSION,
        session_id=session.session_id,
        generated_at=now or datetime.now(UTC),
        ingestion=ingestion,
    )
