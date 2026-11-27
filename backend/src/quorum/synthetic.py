"""Seeded synthetic journal sessions with injectable behavioral patterns.

Development and test data only. Every session produced here carries
data_origin = "synthetic" and must never be presented as evidence about
real traders.

Patterns:
  revenge      fast (1-8 min), same-symbol/same-side, 1.8-2.5x sized re-entry after losses
  escalation   size grows 1.4x per consecutive loss within a losing streak
  loss_holding losers held ~3x longer, 60% close beyond the stop, adds while underwater
  overtrading  ~25% of days are bursts of short, small-move scalps (fee drag, burstiness)
  (none)       clean: independent timing and sizing
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

import numpy as np

from quorum.ingestion.canonicalize import classify_outcome, compute_capabilities
from quorum.rules import DEFAULT_SEED
from quorum.schemas.canonical import AccountInfo, CanonicalSession, CanonicalTrade, SourceInfo

Pattern = Literal["revenge", "escalation", "loss_holding", "overtrading"]
ALL_PATTERNS: tuple[Pattern, ...] = ("revenge", "escalation", "loss_holding", "overtrading")

_SYMBOLS = {"BTCUSDT": 30_000.0, "ETHUSDT": 2_000.0}
_FEE_RATE = 0.0004  # per side, taker-like
_STOP_FRAC = 0.01  # stop distance as a fraction of entry


@dataclass(frozen=True)
class SynthConfig:
    n_trades: int = 200
    seed: int = DEFAULT_SEED
    patterns: frozenset[Pattern] = field(default_factory=frozenset)
    win_rate: float = 0.5
    base_notional: float = 1_000.0
    starting_balance: float | None = 10_000.0
    with_stops: bool = True
    with_fees: bool = True
    with_tags: bool = False
    with_adds: bool = True
    start: datetime = datetime(2026, 1, 5, tzinfo=UTC)


def generate_session(cfg: SynthConfig) -> CanonicalSession:
    rng = np.random.default_rng(cfg.seed)
    p = cfg.patterns
    trades: list[CanonicalTrade] = []
    t = cfg.start
    last_outcome: str | None = None
    last_symbol, last_side = "BTCUSDT", "long"
    loss_streak = 0
    burst_days: set[int] = set()
    if "overtrading" in p:
        burst_days = {d for d in range(400) if rng.random() < 0.25}

    for i in range(cfg.n_trades):
        day_idx = (t - cfg.start).days
        burst = day_idx in burst_days
        revenge_now = "revenge" in p and last_outcome == "loss" and rng.random() < 0.85

        # --- timing --------------------------------------------------------
        if revenge_now:
            gap_min = float(rng.uniform(1, 8))
        elif burst:
            gap_min = 16 + float(rng.exponential(8))
        else:
            gap_min = 20 + float(rng.exponential(180))
        opened = t + timedelta(minutes=gap_min) if i > 0 else t

        # --- instrument and direction -------------------------------------
        if revenge_now and rng.random() < 0.85:
            symbol, side = last_symbol, last_side
        else:
            symbol = str(rng.choice(list(_SYMBOLS)))
            side = "long" if rng.random() < 0.5 else "short"

        # --- size ------------------------------------------------------------
        notional = cfg.base_notional * float(rng.lognormal(0.0, 0.1))
        if revenge_now:
            notional *= float(rng.uniform(1.8, 2.5))
        if "escalation" in p and loss_streak >= 1:
            notional *= 1.4**loss_streak

        # --- outcome and prices ---------------------------------------------
        entry = _SYMBOLS[symbol] * float(rng.lognormal(0.0, 0.05))
        qty = notional / entry
        stop_dist = entry * _STOP_FRAC
        is_win = rng.random() < cfg.win_rate
        small_move = burst
        if is_win:
            move = stop_dist * (
                float(rng.uniform(0.15, 0.4)) if small_move else float(rng.uniform(1.0, 2.5))
            )
        else:
            if "loss_holding" in p and rng.random() < 0.6:
                move = -stop_dist * float(rng.uniform(1.3, 2.5))
            elif small_move:
                move = -stop_dist * float(rng.uniform(0.15, 0.4))
            else:
                move = -stop_dist * float(rng.uniform(0.8, 1.0))
        sign = 1.0 if side == "long" else -1.0
        exit_price = entry + sign * move

        # --- hold time ------------------------------------------------------
        hold_min = float(rng.lognormal(np.log(6 if burst else 60), 0.5))
        if not is_win and "loss_holding" in p:
            hold_min *= 3.0
        closed = opened + timedelta(minutes=hold_min)

        # --- adds -------------------------------------------------------------
        adds_count: int | None = None
        adds_underwater: int | None = None
        if cfg.with_adds:
            if not is_win and "loss_holding" in p and rng.random() < 0.7:
                adds_count = int(rng.integers(1, 3))
                adds_underwater = adds_count
            elif rng.random() < 0.15:
                adds_count = 1
                adds_underwater = 1 if rng.random() < 0.15 else 0
            else:
                adds_count, adds_underwater = 0, 0

        fees = _FEE_RATE * qty * (entry + exit_price) if cfg.with_fees else None
        gross = sign * (exit_price - entry) * qty
        net = gross - (fees or 0.0)
        stop_price = entry - sign * stop_dist if cfg.with_stops else None
        risk = stop_dist * qty if cfg.with_stops else None
        outcome = classify_outcome(net, risk, notional, fees)

        trades.append(
            CanonicalTrade(
                trade_id=f"syn-{cfg.seed}-{i:05d}",
                origin="derived",
                source_row=i,
                symbol=symbol,
                instrument_type="perp",
                side=side,
                opened_at=opened,
                closed_at=closed,
                entry_price=entry,
                exit_price=exit_price,
                quantity=qty,
                notional=notional,
                fees=fees,
                realized_pnl=net,
                pnl_source="derived",
                outcome=outcome,
                stop_price=stop_price,
                risk_amount=risk,
                r_multiple=(net / risk) if risk else None,
                adds_count=adds_count,
                adds_underwater=adds_underwater,
                setup_tag=(
                    str(rng.choice(["breakout", "pullback", "range"])) if cfg.with_tags else None
                ),
                exit_reason="unknown",
            )
        )
        # Next decision starts after this position closes (one position at a time).
        t = closed
        last_symbol, last_side = symbol, side
        last_outcome = outcome
        loss_streak = loss_streak + 1 if outcome == "loss" else 0

    account = AccountInfo(
        starting_balance=cfg.starting_balance,
        balance_provenance="user_input" if cfg.starting_balance else "missing",
    )
    tag = "-".join(sorted(p)) or "clean"
    digest = hashlib.sha256(f"{tag}:{cfg.seed}:{cfg.n_trades}".encode()).hexdigest()
    return CanonicalSession(
        session_id=f"synthetic-{tag}-{cfg.seed}",
        mode="journal",
        source=SourceInfo(kind="csv", preset="synthetic", filename=None, sha256=digest),
        account=account,
        capabilities=compute_capabilities(trades, account),
        trades=trades,
        data_origin="synthetic",
        created_at=cfg.start,
    )
