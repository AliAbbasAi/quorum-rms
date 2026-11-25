"""Sequence-only exports (no timestamps), D-019: order from file, times marked missing."""

from __future__ import annotations

import itertools

import pytest

from quorum.ingestion.errors import IngestError
from quorum.ingestion.ingest import ingest_bytes
from quorum.ingestion.mapping import ColumnMapping
from quorum.report.build import build_report

MAPPING = ColumnMapping(
    columns={
        "trade_id": "#",
        "side": "side",
        "symbol": "asset",
        "quantity": "size",
        "entry_price": "entry",
        "exit_price": "exit",
        "realized_pnl": "net",
        "fees": "implied fees",
    },
    time_mode="sequence",
    derived_fields=["fees"],
)


def _csv(n: int) -> bytes:
    lines = ["#,Side,Asset,Size,Entry,Exit,Net,Implied fees"]
    for i in range(1, n + 1):
        if i % 3 == 0:  # loss: short, price rose 1; gross -10, fee 0.8
            lines.append(f"{i},Short,ZEC,10,100,101,-10.8,0.8")
        else:  # win: long, price rose 2; gross +20, fee 0.8
            lines.append(f"{i},Long,ZEC,10,100,102,19.2,0.8")
    return "\n".join(lines).encode()


def test_sequence_import_marks_times_missing_and_keeps_order() -> None:
    r = ingest_bytes(_csv(30), mapping=MAPPING)
    trades = r.session.trades
    assert [t.trade_id for t in trades] == [str(i) for i in range(1, 31)]
    t = trades[0]
    assert t.field_provenance["opened_at"] == "missing"
    assert t.field_provenance["closed_at"] == "missing"
    assert t.field_provenance["fees"] == "derived"
    assert t.field_provenance["realized_pnl"] == "reported"
    assert t.pnl_source == "reported"
    assert all(a.closed_at < b.opened_at for a, b in itertools.pairwise(trades))
    assert any("no timestamps" in w for w in r.warnings)


def test_sequence_mode_still_requires_prices() -> None:
    bad = ColumnMapping(columns={"side": "side", "symbol": "asset"}, time_mode="sequence")
    with pytest.raises(IngestError, match="entry_price"):
        ingest_bytes(_csv(5), mapping=bad)


def test_timestamp_mode_rejects_missing_times() -> None:
    plain = MAPPING.model_copy(update={"time_mode": "timestamps"})
    with pytest.raises(IngestError, match="opened_at"):
        ingest_bytes(_csv(5), mapping=plain)


def test_report_on_sequence_data_gates_time_metrics() -> None:
    r = ingest_bytes(_csv(60), mapping=MAPPING, starting_balance=5000)
    rep = build_report(r.session, warnings=r.warnings)
    by_id = {m.id: m for m in [*rep.behavioral, *rep.systematic]}
    for fid in ("F01", "F03", "F06", "F08", "F15", "S12", "S13"):
        assert by_id[fid].measured.status == "not_computable", fid
        assert by_id[fid].measured.reason
    for fid in ("F02", "F04", "F09", "F11", "S01", "S03", "S05", "S06", "S07", "S10"):
        assert by_id[fid].measured.status in ("computed", "insufficient_data"), fid
    # 2 wins of +19.2 then a loss of -10.8, repeated: win rate 40/60
    assert by_id["S01"].measured.value == pytest.approx(40 / 60)
    assert by_id["F07"].measured.status == "computed"  # derived fees still usable
