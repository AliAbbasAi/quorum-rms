"""Replay core shared by the exact evaluator and the Monte Carlo (PROP_RULES.md §3, D-020, D-023).

Pure function over plain lists so both paths use identical rule logic.

Per event (one closed trade), in order:
  day roll -> max_days -> apply PnL -> max loss -> daily loss -> per-trade rules ->
  profitable-days window -> target (+ min trading days + consistency) -> next phase.

Profile-driven semantics (rs = RuleSet):
- breach_op "lt": breach when balance < floor; "le": breach when balance <= floor (at the floor).
- Max loss floor: static = start - p x start; trailing = high - p x start, high = closed-balance
  high (trailing_intraday, trailing_equity*) or high of start-of-day balances (trailing_eod).
  max_loss_lock_at_initial caps the floor at the start; trailing_lock_after_profit_pct locks the
  floor at the start once the high reaches start x (1 + pct).
  (*journal approximation: equity = closed balance; flagged)
- Daily floor = anchor - p x reference: anchor = start-of-day balance; reference = phase start
  (initial_balance) or the anchor (all other bases; equity-based bases use balance in journals).
- Targets pass when reached (>=). Consistency: breach | pass_condition (target not passed until
  it holds) | reward_condition (not checked here). Each new phase starts at the account size.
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
    days: set[int] = field(default_factory=set)  # days with a closed trade
    open_days: set[int] = field(default_factory=set)  # days with an opened trade
    day_profit: dict[int, float] = field(default_factory=dict)
    target_reached_blocked: str | None = None  # condition holding back a reached target

    @property
    def profit_pct(self) -> float:
        return 100.0 * (self.end_balance - self.start_balance) / self.start_balance


@dataclass
class TraceRow:
    event: int
    phase: int
    day: int | None
    balance: float
    daily_floor: float | None
    max_loss_floor: float | None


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
    flags: set[str] = field(default_factory=set)
    pnls: list[float] = field(default_factory=list)  # per-event account PnL (record=True)
    trace: list[TraceRow] = field(default_factory=list)  # per-event floors (record=True)


def consistency_share(day_profit: dict[int, float], basis: str) -> float | None:
    """Best day as % of total profit (or of positive days' profit). None if no profit."""
    if not day_profit:
        return None
    best = max(day_profit.values())
    if basis == "positive_days_profit":
        denom = sum(v for v in day_profit.values() if v > 0)
    else:
        denom = sum(day_profit.values())
    if denom <= 0 or best <= 0:
        return None
    return 100.0 * best / denom


def replay(
    rs: RuleSet,
    amounts: Sequence[float],
    return_scaled: bool,
    days: Sequence[int] | None = None,
    risk_pct: Sequence[float | None] | None = None,
    leverage: Sequence[float | None] | None = None,
    weekend: Sequence[bool] | None = None,
    record: bool = False,
    open_days: Sequence[int] | None = None,
) -> Outcome:
    lim = rs.limits
    size = rs.account_size
    le = rs.breach_op == "le"

    def breached(value: float, floor: float) -> bool:
        return value <= floor + EPS * size if le else value < floor - EPS * size

    phases = [PhaseStat(p.name) for p in rs.phases]
    out = Outcome(status="incomplete", phases=phases)
    pi = 0
    spec = rs.phases[0]
    ps = phases[0]
    ps.status, ps.start_balance, ps.end_balance = "in_progress", size, size
    balance = start = hwm = hwm_eod = day_start = size
    locked = False
    cur_day: int | None = None
    first_day: int | None = None
    pd_window_start: int | None = None
    all_days: set[int] = set()
    mtype = lim.max_loss_type
    trailing = mtype != "static"
    if mtype == "trailing_eod" and days is None:
        out.flags.add("trailing_eod_approximated_per_trade")
    if mtype == "trailing_equity":
        out.flags.add("trailing_equity_uses_closed_balance")
    if lim.daily_loss_basis in ("start_of_day_equity", "max_open_balance_equity"):
        out.flags.add("daily_equity_basis_uses_balance")
    count_opened = rs.trading_day_counts == "opened" and open_days is not None
    pdays = lim.profitable_days

    def units(k: int) -> int:
        return len(all_days) if days is not None else k + 1

    def fail(rule: str, k: int, value: float, limit: float) -> Outcome:
        if record and (not out.trace or out.trace[-1].event != k):
            out.trace.append(TraceRow(k, pi, cur_day, balance, None, None))
        ps.status = "failed"
        ps.end_balance = balance
        out.status, out.rule, out.event, out.phase_index = "failed", rule, k, pi
        out.value_pct, out.limit_pct = value, limit
        out.units_used = units(k)
        return out

    def max_floor() -> tuple[float, float] | None:
        """(floor, reference high) for the max-loss rule, or None if no rule."""
        if lim.max_loss_pct is None:
            return None
        if locked:
            return start, start
        if not trailing:
            ref = start
        elif mtype == "trailing_eod" and days is not None:
            ref = hwm_eod
        else:
            ref = hwm
        floor = ref - lim.max_loss_pct / 100.0 * start
        if trailing and lim.max_loss_lock_at_initial:
            floor = min(floor, start)
        return floor, ref

    for k, amt in enumerate(amounts):
        day = days[k] if days is not None else None
        if day is not None and day != cur_day:
            if cur_day is not None:
                hwm_eod = max(hwm_eod, balance)
            day_start = balance
            cur_day = day
            if first_day is None:
                first_day = day
            if pd_window_start is None:
                pd_window_start = day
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
            ps.day_profit[day] = ps.day_profit.get(day, 0.0) + pnl
        if count_opened and open_days is not None:
            ps.open_days.add(open_days[k])

        # 1. max loss
        mf = max_floor()
        if mf is not None:
            floor, ref = mf
            if breached(balance, floor):
                return fail("max_loss", k, 100.0 * (ref - balance) / start, lim.max_loss_pct or 0.0)
        hwm = max(hwm, balance)
        if mtype == "trailing_eod" and days is None:
            hwm_eod = hwm
        if lim.trailing_lock_after_profit_pct is not None and trailing and not locked:
            high = hwm_eod if (mtype == "trailing_eod" and days is not None) else hwm
            if high >= start * (1 + lim.trailing_lock_after_profit_pct / 100.0) - EPS * start:
                locked = True

        # 2. daily loss
        dfloor: float | None = None
        if lim.daily_loss_pct is not None and day is not None:
            reference = start if lim.daily_loss_basis == "initial_balance" else day_start
            dfloor = day_start - lim.daily_loss_pct / 100.0 * reference
            if breached(balance, dfloor):
                return fail(
                    "daily_loss",
                    k,
                    100.0 * (day_start - balance) / reference,
                    lim.daily_loss_pct,
                )
        if record:
            mf2 = max_floor()
            out.trace.append(TraceRow(k, pi, day, balance, dfloor, mf2[0] if mf2 else None))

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

        # 4. profitable days: judge each completed window (A3: breach mode)
        if pdays is not None and pdays.mode == "breach" and day is not None:
            assert pd_window_start is not None
            while day >= pd_window_start + pdays.window_days:
                end = pd_window_start + pdays.window_days
                need = pdays.min_profit_pct / 100.0 * size
                n_ok = sum(
                    1
                    for d, v in ps.day_profit.items()
                    if pd_window_start <= d < end and v >= need - EPS * size
                )
                if n_ok < pdays.min_days:
                    return fail("profitable_days", k, float(n_ok), float(pdays.min_days))
                pd_window_start = end

        # 5. target (+ min trading days + consistency)
        if spec.profit_target_pct is not None:
            profit = balance - start
            reached = profit >= spec.profit_target_pct / 100.0 * start - EPS * start
            n_days = len(ps.open_days) if count_opened else len(ps.days)
            days_ok = spec.min_trading_days == 0 or (
                days is not None and n_days >= spec.min_trading_days
            )
            if reached and not days_ok:
                ps.target_reached_blocked = "min_trading_days"
            if reached and days_ok:
                cap = lim.consistency_max_day_share_pct
                if (
                    cap is not None
                    and days is not None
                    and lim.consistency_mode != ("reward_condition")
                ):
                    share = consistency_share(ps.day_profit, lim.consistency_basis)
                    if share is not None and share > cap + EPS:
                        if lim.consistency_mode == "breach":
                            return fail("consistency", k, share, cap)
                        ps.target_reached_blocked = "consistency"
                        continue  # pass_condition: keep trading until it holds
                ps.status = "passed"
                ps.target_reached_blocked = None
                if pi + 1 == len(rs.phases):
                    out.status, out.event, out.phase_index = "passed", k, pi
                    out.units_used = units(k)
                    return out
                pi += 1
                spec, ps = rs.phases[pi], phases[pi]
                balance = start = hwm = hwm_eod = day_start = size
                locked = False
                ps.status, ps.start_balance, ps.end_balance = "in_progress", size, size
                first_day = None
                cur_day = None
                pd_window_start = None

    # end of data: consistency as a breach for a phase without a target
    cap = lim.consistency_max_day_share_pct
    if (
        spec.profit_target_pct is None
        and cap is not None
        and lim.consistency_mode == "breach"
        and days is not None
    ):
        share = consistency_share(ps.day_profit, lim.consistency_basis)
        if share is not None and share > cap + EPS:
            return fail("consistency", len(amounts) - 1, share, cap)
    out.phase_index = pi
    out.units_used = len(all_days) if days is not None else len(amounts)
    return out
