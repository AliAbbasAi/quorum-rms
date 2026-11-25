"""Replay core shared by the exact evaluator and the Monte Carlo (PROP_RULES.md §3).

Pure function over plain lists so both paths use identical rule logic.

Conventions (D-020):
- A limit is breached only when the loss EXCEEDS it; exactly at the limit is allowed.
  A target is reached when profit is AT LEAST the target.
- Check order per event: max loss -> daily loss -> per-trade risk / leverage / weekend ->
  target (+ min trading days) -> consistency at phase end. First violation ends the run.
- Max loss floor: static = start x (1 - p); trailing = high-water mark - p x start, where
  the mark is the closed balance (trailing_intraday) or the end-of-day balance
  (trailing_eod; without a clock, closed balance is used and flagged). With
  lock_at_initial the floor never rises above the phase start balance.
- Daily loss floor = start-of-day balance - p x reference, reference = start-of-day
  balance (start_of_day_balance / start_of_day_equity) or phase start (initial_balance).
- Each new phase starts at the account size.
- Consistency: best day's profit / phase profit must not exceed the cap; checked when
  the target is reached, or at end of data for a phase without a target.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from quorum.schemas.prop import RuleSet

EPS = 1e-9


@dataclass
class PhaseStat:
    name: str
    status: str = "not_started"  # passed | failed | in_progress | not_started
    start_balance: float = 0.0
    end_balance: float = 0.0
    n_trades: int = 0
    days: set[int] = field(default_factory=set)

    @property
    def profit_pct(self) -> float:
        return 100.0 * (self.end_balance - self.start_balance) / self.start_balance


@dataclass
class Outcome:
    status: str  # passed | failed | incomplete
    rule: str | None = None
    event: int | None = None
    phase_index: int = 0
    value_pct: float | None = None
    limit_pct: float | None = None
    units_used: int = 0  # trading days (with clock) or trades (without) until resolution
    phases: list[PhaseStat] = field(default_factory=list)
    flags: set[str] = field(default_factory=set)  # e.g. trailing approximation used
    pnls: list[float] = field(default_factory=list)  # per-event account PnL (record=True)


def replay(
    rs: RuleSet,
    amounts: Sequence[float],
    return_scaled: bool,
    days: Sequence[int] | None = None,
    risk_pct: Sequence[float | None] | None = None,
    leverage: Sequence[float | None] | None = None,
    weekend: Sequence[bool] | None = None,
    record: bool = False,
) -> Outcome:
    lim = rs.limits
    size = rs.account_size
    phases = [PhaseStat(p.name) for p in rs.phases]
    out = Outcome(status="incomplete", phases=phases)
    pi = 0
    spec = rs.phases[0]
    ps = phases[0]
    ps.status, ps.start_balance, ps.end_balance = "in_progress", size, size
    balance = start = hwm = hwm_eod = day_start = size
    cur_day: int | None = None
    first_day: int | None = None
    day_profit: dict[int, float] = {}
    all_days: set[int] = set()
    trailing = lim.max_loss_type != "static"
    if trailing and lim.max_loss_type == "trailing_eod" and days is None:
        out.flags.add("trailing_eod_approximated_per_trade")

    def fail(rule: str, k: int, value: float, limit: float) -> Outcome:
        ps.status = "failed"
        ps.end_balance = balance
        out.status, out.rule, out.event, out.phase_index = "failed", rule, k, pi
        out.value_pct, out.limit_pct = value, limit
        out.units_used = len(all_days) if days is not None else k + 1
        return out

    for k, amt in enumerate(amounts):
        day = days[k] if days is not None else None
        if day is not None and day != cur_day:
            if cur_day is not None:
                hwm_eod = max(hwm_eod, balance)
            day_start = balance
            cur_day = day
            if first_day is None:
                first_day = day
        if (
            day is not None
            and spec.max_days is not None
            and first_day is not None
            and day - first_day + 1 > spec.max_days
        ):
            return fail("max_days", k, float(day - first_day + 1), float(spec.max_days))

        pnl = amt * balance if return_scaled else amt
        balance += pnl
        if record:
            out.pnls.append(pnl)
        ps.n_trades += 1
        ps.end_balance = balance
        if day is not None:
            ps.days.add(day)
            all_days.add(day)
            day_profit[day] = day_profit.get(day, 0.0) + pnl

        # 1. max loss
        if lim.max_loss_pct is not None:
            p = lim.max_loss_pct / 100.0
            if not trailing:
                ref = start
            elif lim.max_loss_type == "trailing_intraday" or days is None:
                ref = hwm
            else:
                ref = hwm_eod
            floor = ref - p * start
            if trailing and lim.max_loss_lock_at_initial:
                floor = min(floor, start)
            if balance < floor - EPS * start:
                return fail("max_loss", k, 100.0 * (ref - balance) / start, lim.max_loss_pct)
        hwm = max(hwm, balance)
        if days is None and lim.max_loss_type == "trailing_eod":
            hwm_eod = hwm

        # 2. daily loss
        if lim.daily_loss_pct is not None and day is not None:
            ref_amt = start if lim.daily_loss_basis == "initial_balance" else day_start
            floor = day_start - lim.daily_loss_pct / 100.0 * ref_amt
            if balance < floor - EPS * start:
                return fail(
                    "daily_loss", k, 100.0 * (day_start - balance) / ref_amt, lim.daily_loss_pct
                )

        # 3. per-trade rules
        if lim.max_risk_per_trade_pct is not None and risk_pct is not None:
            r = risk_pct[k]
            if r is not None and r > lim.max_risk_per_trade_pct + EPS:
                return fail("max_risk_per_trade", k, r, lim.max_risk_per_trade_pct)
        if lim.max_leverage is not None and leverage is not None:
            lv = leverage[k]
            if lv is not None and lv > lim.max_leverage + EPS:
                return fail("max_leverage", k, lv, lim.max_leverage)
        if lim.weekend_holding == "forbidden" and weekend is not None and weekend[k]:
            return fail("weekend_holding", k, 1.0, 0.0)

        # 4. target (+ min trading days), 5. consistency at phase end
        if spec.profit_target_pct is not None:
            profit = balance - start
            reached = profit >= spec.profit_target_pct / 100.0 * start - EPS * start
            days_ok = spec.min_trading_days == 0 or (
                days is not None and len(ps.days) >= spec.min_trading_days
            )
            if reached and days_ok:
                cap = lim.consistency_max_day_share_pct
                if cap is not None and days is not None and profit > 0:
                    best = max(day_profit.values())
                    share = 100.0 * best / profit
                    if share > cap + EPS:
                        return fail("consistency", k, share, cap)
                ps.status = "passed"
                if pi + 1 == len(rs.phases):
                    out.status, out.event, out.phase_index = "passed", k, pi
                    out.units_used = len(all_days) if days is not None else k + 1
                    return out
                pi += 1
                spec, ps = rs.phases[pi], phases[pi]
                balance = start = hwm = hwm_eod = day_start = size
                ps.status, ps.start_balance, ps.end_balance = "in_progress", size, size
                day_profit = {}
                first_day = None
                cur_day = None

    # end of data
    cap = lim.consistency_max_day_share_pct
    if spec.profit_target_pct is None and cap is not None and days is not None:
        profit = balance - start
        if profit > 0 and day_profit:
            share = 100.0 * max(day_profit.values()) / profit
            if share > cap + EPS:
                return fail("consistency", len(amounts) - 1, share, cap)
    out.phase_index = pi
    out.units_used = len(all_days) if days is not None else len(amounts)
    return out
