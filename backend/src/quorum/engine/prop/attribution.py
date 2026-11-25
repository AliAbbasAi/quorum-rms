"""Breach attribution: link a prop breach to behavior (PROP_RULES.md §4).

For the window before a breach (last 24 h with timestamps, else the last 10
trades - D-020) report each trade's PnL on the evaluation account, which
behavioral events it is part of, and the share of the window's loss that came
from flagged trades. Flags reuse the P1 context so definitions match F01/F02/F04/F10.
"""

from __future__ import annotations

from datetime import timedelta

from quorum import rules
from quorum.engine.behavioral.features import _beyond_stop
from quorum.engine.context import Context
from quorum.engine.prop.timeline import Timeline
from quorum.schemas.prop import AttributedTrade, Attribution

FLAG_LABELS = {
    "F01": "F01 fast re-entry after a loss",
    "F02": "F02 size step-up after a loss",
    "F04": "F04 size escalation within a losing streak",
    "F10": "F10 loss closed beyond the stop",
}


def behavior_flags(ctx: Context) -> tuple[dict[str, set[str]], list[str]]:
    """trade_id -> flag ids, plus the list of flags that could be evaluated on this data."""
    flags: dict[str, set[str]] = {t.trade_id: set() for t in ctx.trades}
    checked: list[str] = ["F02", "F04"]
    for i, t in enumerate(ctx.trades):
        j = ctx.next_entry[i]
        if t.outcome != "loss" or j is None:
            continue
        nxt = ctx.trades[j]
        lat = ctx.latency_min[i]
        if ctx.timing_ok and lat is not None and lat <= ctx.tau_min:
            flags[nxt.trade_id].add("F01")
        base = ctx.baseline[j]
        if base is not None and nxt.notional >= rules.F02_STEP_UP * base:
            flags[nxt.trade_id].add("F02")
    if ctx.timing_ok:
        checked.insert(0, "F01")

    streak: list[str] = []
    first_size = 0.0
    for t in ctx.trades:
        if t.outcome == "scratch":
            continue
        if t.outcome == "loss":
            if not streak:
                first_size = t.notional
            elif t.notional >= rules.F04_ESCALATION * first_size:
                flags[t.trade_id].add("F04")
            streak.append(t.trade_id)
        else:
            streak = []

    if ctx.has("stops"):
        checked.append("F10")
        for t in ctx.trades:
            if t.outcome == "loss" and _beyond_stop(t):
                flags[t.trade_id].add("F10")
    return flags, checked


def attribute(ctx: Context, tl: Timeline, breach_event: int, pnls: list[float]) -> Attribution:
    f = ctx.factory
    breach_trade = tl.trades[breach_event]
    if ctx.clock_ok:
        start = breach_trade.closed_at - timedelta(hours=rules.PROP_WINDOW_HOURS)
        idx = [k for k in range(breach_event + 1) if tl.trades[k].closed_at >= start]
        window = f"{rules.PROP_WINDOW_HOURS} hours before the breach"
    else:
        lo = max(0, breach_event + 1 - rules.PROP_WINDOW_TRADES)
        idx = list(range(lo, breach_event + 1))
        window = f"last {len(idx)} trades before the breach (no timestamps in export)"

    flags, checked = behavior_flags(ctx)
    items: list[AttributedTrade] = []
    loss_total = flagged_loss = 0.0
    flagged_ids: list[str] = []
    seen_labels: list[str] = []
    for k in idx:
        t = tl.trades[k]
        fl = sorted(flags.get(t.trade_id, set()))
        pnl = pnls[k]
        items.append(
            AttributedTrade(
                trade_id=t.trade_id,
                pnl=f.observed(pnl, "account currency", n_obs=1, refs=[t.trade_id]),
                flags=[FLAG_LABELS[x] for x in fl],
            )
        )
        if pnl < 0:
            loss_total += -pnl
            if fl:
                flagged_loss += -pnl
                flagged_ids.append(t.trade_id)
                seen_labels += [FLAG_LABELS[x] for x in fl if FLAG_LABELS[x] not in seen_labels]

    checked_txt = ", ".join(checked)
    if loss_total <= 0:
        share = f.missing("not_computable", "no losing trades in the window", "share of loss")
        finding = f"No losing trades in the {window}."
    else:
        value = flagged_loss / loss_total
        share = f.observed(value, "share of loss", n_obs=len(idx), refs=flagged_ids)
        if flagged_ids:
            finding = (
                f"In the {window}, {value:.0%} of the loss came from {len(flagged_ids)} "
                f"trade(s) flagged as: {'; '.join(seen_labels)}."
            )
        else:
            finding = (
                f"In the {window}, none of the loss came from trades flagged by the "
                f"behaviors checkable in this data ({checked_txt})."
            )
    return Attribution(window=window, trades=items, flagged_share_of_loss=share, finding=finding)
