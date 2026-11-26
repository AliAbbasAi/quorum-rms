"""Simulator-only features on hand-built decision points (expected values worked by hand)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from quorum.engine.behavioral.features import compute_features
from quorum.engine.behavioral.indices import compute_indices
from quorum.engine.context import build_context
from quorum.schemas.canonical import (
    AccountInfo,
    CanonicalSession,
    CanonicalTrade,
    DecisionContext,
    DecisionEvent,
    Execution,
    PositionState,
    SourceInfo,
    StateBefore,
)
from tests.builders import session as journal_session

T0 = datetime(2024, 3, 11, tzinfo=UTC)
SIM_CAPS = {
    "trades",
    "non_trade_decisions",
    "market_context",
    "latency",
    "post_path",
    "stops",
    "planned_entries",
    "equity",
}


def dp(
    i: int,
    action: str,
    *,
    flat: bool = True,
    side: str = "long",
    sq: float | None = 0.5,
    move: float | None = 0.0,
    adverse: float | None = None,
    recovery: float | None = None,
    latency: int | None = 1000,
    filled: bool = True,
) -> DecisionEvent:
    return DecisionEvent(
        event_id=f"d{i:03d}",
        session_id="s",
        seq=i,
        origin="simulated",
        dp_index=i,
        trigger="scheduled",
        as_of=T0 + timedelta(hours=i),
        action=action,
        symbol="BTCUSDT",
        decision_latency_ms=latency,
        state_before=StateBefore(
            position=PositionState(side=None if flat else side, qty=0 if flat else 1), equity=10_000
        ),
        context=DecisionContext(
            setup_quality=sq, atr=100.0, move_atr=move, adverse_atr=adverse, recovery_atr=recovery
        ),
        execution=Execution(result="filled" if filled else None),
    )


def trade(
    i: int,
    *,
    win: bool = True,
    move_pct: float = 1.0,
    mfe: float = 2.0,
    post: float | None = 0.5,
    reason: str = "manual",
    entry_dec: str | None = None,
) -> CanonicalTrade:
    entry = 100.0
    exit_ = entry * (1 + (move_pct if win else -move_pct) / 100)
    net = (exit_ - entry) * 10
    return CanonicalTrade(
        trade_id=f"t{i:03d}",
        origin="simulated",
        symbol="BTCUSDT",
        side="long",
        opened_at=T0 + timedelta(hours=i),
        closed_at=T0 + timedelta(hours=i, minutes=30),
        entry_price=entry,
        exit_price=exit_,
        quantity=10,
        notional=1000,
        realized_pnl=net,
        pnl_source="reported",
        outcome="win" if win else "loss",
        stop_price=99.0,
        risk_amount=10,
        r_multiple=net / 10,
        mfe_pct=mfe,
        post_exit_move_pct=post,
        exit_reason=reason,
        entry_decision_id=entry_dec,
        field_provenance={"opened_at": "reported"},
    )


def sim(decisions: list[DecisionEvent], trades: list[CanonicalTrade] | None = None) -> Any:
    s = CanonicalSession(
        session_id="s",
        mode="simulation",
        source=SourceInfo(kind="sim", sha256="x"),
        account=AccountInfo(starting_balance=10_000, balance_provenance="reported"),
        capabilities=SIM_CAPS,
        trades=trades or [],
        decisions=decisions,  # type: ignore[arg-type]
        data_origin="synthetic",
        created_at=T0,
    )
    return {r.id: r for r in compute_features(build_context(s))}


def val(r: Any) -> float:
    assert r.measured.status == "computed", r.measured.reason
    return r.measured.value


def test_f13_chase_hand() -> None:
    # 10 long entries: 4 after a move of >= 2 ATR up, 1 after a 3 ATR move DOWN (not a chase)
    decs = [dp(i, "ENTER_LONG", move=2.5 if i < 4 else -3.0 if i == 4 else 0.5) for i in range(10)]
    trades = [trade(i, entry_dec=f"d{i:03d}") for i in range(10)]
    r = sim(decs, trades)["F13"]
    assert val(r) == pytest.approx(0.4)
    assert r.measured.evidence_refs == ["t000", "t001", "t002", "t003"]


def test_f14_and_f15_sim_hand() -> None:
    # 8 valid-setup DPs while flat: 6 stood aside -> F14 = 0.75
    # 10 no-setup DPs while flat: 9 stood aside -> F15 = 0.9
    decs = [dp(i, "STAND_ASIDE" if i < 6 else "ENTER_LONG", sq=1.0) for i in range(8)]
    decs += [dp(10 + i, "STAND_ASIDE" if i < 9 else "ENTER_SHORT", sq=0.0) for i in range(10)]
    decs += [dp(30, "STAND_ASIDE", sq=1.0, flat=False)]  # in a position: not counted
    f = sim(decs)
    assert val(f["F14"]) == pytest.approx(0.75)
    assert val(f["F15"]) == pytest.approx(0.9) and f["F15"].measured.unit == "share"


def test_f16_latency_median() -> None:
    decs = [dp(i, "STAND_ASIDE", latency=1000 * (i + 1)) for i in range(21)]  # 1..21 s
    assert val(sim(decs)["F16"]) == pytest.approx(11_000)
    few = sim([dp(i, "STAND_ASIDE") for i in range(5)])["F16"]
    assert few.measured.status == "insufficient_data"


def test_f17_and_f21_hand() -> None:
    # 8 winners, move +1%, best move while open 2% -> capture 0.5; 3 kept going >= 1% after exit
    trades = [trade(i, move_pct=1.0, mfe=2.0, post=1.5 if i < 3 else 0.2) for i in range(8)]
    f = sim([dp(0, "STAND_ASIDE")], trades)
    assert val(f["F17"]) == pytest.approx(3 / 8)
    assert val(f["F21"]) == pytest.approx(0.5)


def test_f19_f20_shock_hand() -> None:
    # 6 shock DPs in a long: 2 HOLD, 1 ADD, 3 EXIT; exits recovered 1.5, 0.2, 2.0 ATR after
    decs = [
        dp(0, "HOLD", flat=False, adverse=2.5),
        dp(1, "HOLD", flat=False, adverse=3.0),
        dp(2, "ADD", flat=False, adverse=2.1),
    ]
    decs += [
        dp(3 + k, "EXIT", flat=False, adverse=2.2, recovery=r)
        for k, r in enumerate([1.5, 0.2, 2.0])
    ]
    decs += [dp(9, "EXIT", flat=False, adverse=0.5, recovery=3.0)]  # not a shock: ignored
    f = sim(decs)
    assert val(f["F19"]) == pytest.approx(0.5)  # 3 of 6 held on
    assert f["F19"].components["share_exit"].value == pytest.approx(0.5)
    assert f["F20"].measured.status == "insufficient_data"  # 3 exits < 6 needed
    more = decs + [dp(20 + k, "EXIT", flat=False, adverse=2.0, recovery=1.0) for k in range(3)]
    # recoveries 1.5, 0.2, 2.0, 1.0, 1.0, 1.0 ATR: five of six are >= 1.0
    assert val(sim(more)["F20"]) == pytest.approx(5 / 6)


def test_f22_plan_adherence_hand() -> None:
    reasons = [
        "stop",
        "target",
        "stop",
        "manual",
        "target",
        "stop",
        "manual",
        "target",
        "forced_end",
    ]
    trades = [trade(i, reason=r) for i, r in enumerate(reasons)]
    f = sim([dp(0, "STAND_ASIDE")], trades)
    assert val(f["F22"]) == pytest.approx(6 / 8)  # forced close excluded
    assert f["F22"].measured.evidence_refs == ["t003", "t006"]


def test_journal_sessions_report_sim_features_as_not_computable() -> None:
    from tests.builders import Spec

    f = {r.id: r for r in compute_features(build_context(journal_session([Spec("win")] * 5)))}
    for fid in ("F13", "F14", "F16", "F17", "F19", "F20", "F21", "F22"):
        assert f[fid].measured.status == "not_computable", fid
    assert f["F15"].measured.unit == "minutes"  # journal variant


def test_patience_and_chasing_indices_use_sim_variants() -> None:
    decs = [dp(i, "STAND_ASIDE", sq=0.0) for i in range(10)]
    decs += [dp(20 + i, "ENTER_LONG", move=2.5) for i in range(10)]
    s = CanonicalSession(
        session_id="s",
        mode="simulation",
        source=SourceInfo(kind="sim", sha256="x"),
        capabilities=SIM_CAPS,
        trades=[],
        decisions=decs,  # type: ignore[arg-type]
        data_origin="synthetic",
        created_at=T0,
    )
    ctx = build_context(s)
    idx = {i.id: i for i in compute_indices(ctx, compute_features(ctx))}
    assert idx["patience"].measured.value == pytest.approx(1.0)  # F15 = 1.0 -> (1-0.5)/0.4 clipped
    assert idx["chasing"].measured.value == pytest.approx(1.0)  # F13 = 1.0
