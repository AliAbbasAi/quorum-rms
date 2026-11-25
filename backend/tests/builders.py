"""Deterministic hand-built sessions for tests. Prices: entry 100, stop 99 (1R = 1 point)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from quorum.engine.context import Context, build_context
from quorum.ingestion.canonicalize import classify_outcome, compute_capabilities
from quorum.schemas.canonical import (
    AccountInfo,
    CanonicalSession,
    CanonicalTrade,
    FieldProv,
    SourceInfo,
)

T0 = datetime(2026, 1, 5, 0, 0, tzinfo=UTC)


@dataclass
class Spec:
    outcome: str  # "win" | "loss"
    gap: float = 60.0  # minutes from previous close to this open
    hold: float = 30.0  # minutes
    notional: float = 1000.0
    move: float = 1.0  # absolute price move from entry 100
    side: str = "long"
    symbol: str = "BTCUSDT"
    stop: bool = True
    fees: float | None = None
    adds: int | None = None
    adds_uw: int | None = None
    at: datetime | None = None  # explicit open time overrides gap
    tag: str | None = None


def make_trades(specs: list[Spec], missing_open: bool = False) -> list[CanonicalTrade]:
    trades: list[CanonicalTrade] = []
    t = T0
    for i, s in enumerate(specs):
        opened = s.at or (t + timedelta(minutes=s.gap) if i else t)
        closed = opened + timedelta(minutes=s.hold)
        sign = 1.0 if s.side == "long" else -1.0
        direction = 1.0 if s.outcome == "win" else -1.0
        entry = 100.0
        exit_ = entry + sign * direction * s.move
        qty = s.notional / entry
        stop = entry - sign * 1.0 if s.stop else None
        gross = sign * (exit_ - entry) * qty
        net = gross - (s.fees or 0.0)
        risk = abs(entry - stop) * qty if stop else None
        prov: dict[str, FieldProv] = {"opened_at": "missing" if missing_open else "reported"}
        trades.append(
            CanonicalTrade(
                trade_id=f"t{i:03d}",
                symbol=s.symbol,
                side=s.side,  # type: ignore[arg-type]
                opened_at=opened,
                closed_at=closed,
                entry_price=entry,
                exit_price=exit_,
                quantity=qty,
                notional=s.notional,
                fees=s.fees,
                realized_pnl=net,
                pnl_source="reported",
                outcome=classify_outcome(net, risk, s.notional),
                stop_price=stop,
                risk_amount=risk,
                r_multiple=net / risk if risk else None,
                adds_count=s.adds,
                adds_underwater=s.adds_uw,
                setup_tag=s.tag,
                field_provenance=prov,
            )
        )
        t = closed
    return trades


def session(
    specs: list[Spec],
    balance: float | None = None,
    missing_open: bool = False,
    origin: str = "real",
) -> CanonicalSession:
    trades = make_trades(specs, missing_open)
    account = AccountInfo(
        starting_balance=balance,
        balance_provenance="user_input" if balance else "missing",
    )
    return CanonicalSession(
        session_id="test",
        mode="journal",
        source=SourceInfo(kind="csv", preset="test", sha256="0" * 64),
        account=account,
        capabilities=compute_capabilities(trades, account),
        trades=trades,
        data_origin=origin,  # type: ignore[arg-type]
        created_at=T0,
    )


def ctx(specs: list[Spec], **kw: object) -> Context:
    return build_context(session(specs, **kw))  # type: ignore[arg-type]
