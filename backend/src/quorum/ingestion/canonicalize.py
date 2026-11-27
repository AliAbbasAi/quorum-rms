"""Canonicalization helpers shared by ingestion and the synthetic generator."""

from __future__ import annotations

from collections.abc import Sequence

from quorum import rules
from quorum.schemas.canonical import AccountInfo, CanonicalTrade, Capability, Outcome


def classify_outcome(
    net_pnl: float, risk_amount: float | None, notional: float, fees: float | None = None
) -> Outcome:
    """Breakeven (scratch) rule, D-035: |net| <= 0.1R when the trade has a stop; otherwise
    |net| <= 25% of the trade's own fees when they are known; otherwise <= 0.02% of notional."""
    if risk_amount is not None and risk_amount > 0:
        threshold = rules.SCRATCH_MAX_R * risk_amount
    elif fees is not None and fees > 0:
        threshold = rules.SCRATCH_MAX_FEE_FRAC * fees
    else:
        threshold = rules.SCRATCH_MAX_NOTIONAL_FRAC * notional
    if abs(net_pnl) <= threshold:
        return "scratch"
    return "win" if net_pnl > 0 else "loss"


def _frac(trades: Sequence[CanonicalTrade], present: int) -> float:
    return present / len(trades) if trades else 0.0


def compute_capabilities(trades: Sequence[CanonicalTrade], account: AccountInfo) -> set[Capability]:
    """Derive capability flags (SCHEMA.md §4) for journal data."""
    caps: set[Capability] = set()
    if not trades:
        return caps
    caps.add("trades")
    if _frac(trades, sum(t.fees is not None for t in trades)) >= rules.CAP_FEES_FRAC:
        caps.add("fees")
    if _frac(trades, sum(t.stop_price is not None for t in trades)) >= rules.CAP_STOPS_FRAC:
        caps.add("stops")
    if account.starting_balance is not None:
        caps.add("equity")
    if any(t.adds_count is not None for t in trades):
        caps.add("scale_ins")
    if _frac(trades, sum(bool(t.setup_tag) for t in trades)) >= rules.CAP_SETUP_TAGS_FRAC:
        caps.add("setup_tags")
    if any(t.planned_entry_time is not None for t in trades):
        caps.add("planned_entries")
    return caps
