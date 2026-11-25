"""Evaluate a session against a prop rule set -> PropResult (PROP_RULES.md §3-5)."""

from __future__ import annotations

from datetime import UTC, datetime

from quorum import rules
from quorum.engine.context import Context, build_context
from quorum.engine.evidence import MeasuredFactory
from quorum.engine.prop.attribution import attribute
from quorum.engine.prop.core import Outcome, consistency_share, replay
from quorum.engine.prop.montecarlo import pass_probability
from quorum.engine.prop.timeline import Sizing, Timeline, build_timeline
from quorum.schemas.canonical import CanonicalSession
from quorum.schemas.prop import (
    Breach,
    ConditionStatus,
    PhaseProgress,
    PropResult,
    RuleSet,
    TimelinePoint,
)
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
    "profitable_days": "qualifying profitable days in the window",
}
SIM_ONLY = "needs live floating P&L or a market calendar: evaluated in the simulator (P4)"
FLAG_NOTES = {
    "trailing_eod_approximated_per_trade": (
        "No timestamps: the end-of-day trailing drawdown is approximated by trailing the "
        "balance after every trade (stricter than the real rule)."
    ),
    "trailing_equity_uses_closed_balance": (
        "This profile trails peak equity; a trade journal only shows closed balance, so the "
        "peak used here can be lower than the real one (optimistic)."
    ),
    "daily_equity_basis_uses_balance": (
        "This profile measures daily loss from an opening equity snapshot; a trade journal "
        "only shows closed balance, so the opening balance is used."
    ),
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
    if lim.profitable_days is not None and tl.days is None:
        out["profitable_days"] = NO_CLOCK
    if lim.max_open_risk_pct is not None:
        out["max_open_risk"] = SIM_ONLY
    if lim.inactivity_days is not None:
        out["inactivity"] = "evaluated in simulator sessions only (A7)"
    if lim.news_restricted:
        out["news_trading"] = "news windows are not simulated yet (A5)"
    return out


def conditions(
    rs: RuleSet, out: Outcome, has_days: bool, f: MeasuredFactory
) -> list[ConditionStatus]:
    """Pass/reward conditions that do not breach the account, with their measured values."""
    res: list[ConditionStatus] = []
    lim = rs.limits
    ps = out.phases[out.phase_index]
    cap = lim.consistency_max_day_share_pct
    if cap is not None and lim.consistency_mode != "breach":
        kind = "pass_condition" if lim.consistency_mode == "pass_condition" else "reward_condition"
        c = ConditionStatus(name="consistency", kind=kind, met=None, limit=cap, detail=NO_CLOCK)
        if has_days:
            share = consistency_share(ps.day_profit, lim.consistency_basis)
            basis = (
                "total profit" if lim.consistency_basis == "total_profit" else "positive-day profit"
            )
            if share is None:
                c.detail = "no profit yet, so the best-day share is undefined"
            else:
                c.met = share <= cap
                c.value = f.observed(share, "% of profit from best day", n_obs=len(ps.day_profit))
                c.detail = f"best day = {share:.2f}% of {basis} (limit {cap:g}%)"
                if ps.target_reached_blocked == "consistency":
                    c.detail += "; target reached but not passed until this holds"
        res.append(c)
    pdays = lim.profitable_days
    if pdays is not None and pdays.mode == "reward_condition":
        c = ConditionStatus(
            name="profitable_days",
            kind="reward_condition",
            met=None,
            limit=float(pdays.min_days),
            detail=NO_CLOCK,
        )
        if has_days and ps.day_profit:
            need = pdays.min_profit_pct / 100.0 * rs.account_size
            last = max(ps.day_profit)
            window = [d for d in ps.day_profit if last - pdays.window_days < d <= last]
            n_ok = sum(1 for d in window if ps.day_profit[d] >= need)
            c.met = n_ok >= pdays.min_days
            c.value = f.observed(float(n_ok), "qualifying days", n_obs=len(window))
            c.detail = (
                f"{n_ok} days with net closed profit >= {pdays.min_profit_pct:g}% in the last "
                f"{pdays.window_days} days (need {pdays.min_days})"
            )
        res.append(c)
    return res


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
        open_days=tl.open_days,
        risk_pct=tl.risk_pct,
        leverage=tl.leverage,
        weekend=tl.weekend,
        record=True,
    )
    notes += [FLAG_NOTES[fl] for fl in sorted(out.flags) if fl in FLAG_NOTES]
    if rs.provenance is not None:
        p = rs.provenance
        notes = [n for n in notes if n != UNVERIFIED_NOTE]
        notes.insert(0, p.notice)
        notes.insert(
            1,
            f"Rules modelled on {p.firm} {p.product}, verified against official pages on "
            f"{p.verified_on} (status: {p.status}). Firms change rules; check before relying "
            "on it.",
        )
    if rs.trading_day_counts == "opened" and tl.open_days is None and tl.days is not None:
        notes.append("Opening times are missing, so trading days are counted by close date.")
    if out.phases[out.phase_index].target_reached_blocked == "min_trading_days":
        notes.append("Profit target reached, but the minimum number of trading days is not met.")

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
        conditions=conditions(rs, out, tl.days is not None, f),
        timeline=[
            TimelinePoint(
                event=row.event,
                trade_id=tl.trades[row.event].trade_id,
                at=tl.trades[row.event].closed_at if ctx.clock_ok else None,
                phase=rs.phases[row.phase].name,
                balance=row.balance,
                daily_floor=row.daily_floor,
                max_loss_floor=row.max_loss_floor,
            )
            for row in out.trace
        ],
        provenance=rs.provenance,
        pass_probability=pass_probability(rs, tl, f, seed=seed, paths=paths),
        notes=notes,
        data_origin=session.data_origin,
        rules_version=rules.RULES_VERSION,
        session_id=session.session_id,
        generated_at=now or datetime.now(UTC),
        ingestion=ingestion,
    )
