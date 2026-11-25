from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from quorum.rules import RULES_VERSION
from quorum.schemas.canonical import CanonicalSession, CanonicalTrade, SourceInfo
from quorum.schemas.measured import Measured

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def trade(**kw: object) -> CanonicalTrade:
    base: dict[str, object] = dict(
        trade_id="t1",
        symbol=" btcusdt ",
        side="long",
        opened_at=T0,
        closed_at=T0 + timedelta(minutes=5),
        entry_price=100.0,
        exit_price=110.0,
        quantity=1.0,
        notional=100.0,
        outcome="win",
    )
    base.update(kw)
    return CanonicalTrade.model_validate(base)


def test_symbol_normalised_and_net_pnl_derived() -> None:
    t = trade(fees=1.0)
    assert t.symbol == "BTCUSDT"
    assert t.net_pnl == pytest.approx(9.0)
    assert t.hold_seconds == 300


def test_short_gross_pnl_sign() -> None:
    t = trade(side="short", exit_price=90.0)
    assert t.gross_pnl == pytest.approx(10.0)


@pytest.mark.parametrize(
    "kw",
    [
        {"closed_at": T0 - timedelta(seconds=1)},
        {"entry_price": 0.0},
        {"quantity": -1.0},
        {"opened_at": datetime(2026, 1, 1)},  # naive
        {"r_multiple": 1.0},  # without stop
        {"realized_pnl": -50.0},  # price rose 10 on a long, pnl says big loss
        {"extra_field": 1},
    ],
)
def test_trade_validation_rejects(kw: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        trade(**kw)


def test_small_sign_disagreement_within_fees_is_allowed() -> None:
    # gross +0.5, fees 1.0 -> net -0.5 is consistent
    t = trade(exit_price=100.5, fees=1.0, realized_pnl=-0.5)
    assert t.net_pnl == -0.5


def test_session_rejects_duplicate_trade_ids() -> None:
    with pytest.raises(ValidationError):
        CanonicalSession(
            session_id="s",
            mode="journal",
            source=SourceInfo(kind="csv", sha256="x"),
            trades=[trade(), trade()],
            created_at=T0,
        )


def measured(**kw: object) -> Measured:
    base: dict[str, object] = dict(
        value=0.5,
        unit="share",
        kind="metric",
        provenance="engineering_rule",
        status="computed",
        n_obs=10,
        evidence_strength="weak",
        rules_version=RULES_VERSION,
        data_origin="real",
    )
    base.update(kw)
    return Measured.model_validate(base)


def test_measured_valid_states() -> None:
    assert measured().value == 0.5
    m = measured(
        value=None,
        status="insufficient_data",
        reason="needs 3 more losses",
        evidence_strength="insufficient",
    )
    assert m.value is None


@pytest.mark.parametrize(
    "kw",
    [
        {"value": None},  # computed without value
        {"value": float("nan")},
        {"evidence_strength": "insufficient"},  # computed but insufficient
        {"status": "insufficient_data", "evidence_strength": "insufficient"},  # value present
        {
            "value": None,
            "status": "not_computable",
            "evidence_strength": "insufficient",
        },  # no reason
        {"value": None, "status": "not_computable", "reason": "x", "evidence_strength": "weak"},
    ],
)
def test_measured_rejects_inconsistent(kw: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        measured(**kw)
