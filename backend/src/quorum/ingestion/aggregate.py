"""Fills -> round-trip records (FIFO per symbol and position side).

A round trip runs from flat to flat. Entry/exit prices are volume-weighted.
A fill that crosses zero is split: the closing part ends the current round
trip, the remainder opens a new one in the opposite direction (fees split
pro rata). All aggregated fields are marked `derived`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from quorum.ingestion.errors import RowError
from quorum.ingestion.mapping import Record

_EPS = 1e-9

_AGG_DERIVED = frozenset(
    {
        "opened_at",
        "closed_at",
        "entry_price",
        "exit_price",
        "quantity",
        "notional",
        "fees",
        "realized_pnl",
        "adds_count",
        "adds_underwater",
        "first_entry_price",
    }
)


@dataclass(frozen=True)
class Fill:
    row: int
    time: datetime
    symbol: str
    side: Literal["BUY", "SELL"]
    price: float
    qty: float
    fee: float | None  # in quote currency; None if unknown / other asset
    realized: float | None  # gross realized PnL reported on this fill
    position_key: str = ""  # hedge-mode position side, "" in one-way mode


@dataclass
class _Trip:
    direction: Literal["long", "short"]
    opened_at: datetime
    first_row: int
    first_price: float
    pos: float = 0.0
    open_qty: float = 0.0
    open_cost: float = 0.0
    close_qty: float = 0.0
    close_cost: float = 0.0
    closed_at: datetime | None = None
    fees: float = 0.0
    fees_known: bool = True
    realized: float = 0.0
    realized_known: bool = True
    adds: int = 0
    adds_underwater: int = 0
    rows: list[int] = field(default_factory=list)

    def add_fee(self, fee: float | None, frac: float) -> None:
        if fee is None:
            self.fees_known = False
        else:
            self.fees += abs(fee) * frac

    def open(self, price: float, qty: float, fee: float | None, frac: float, row: int) -> None:
        if self.open_qty > 0:
            self.adds += 1
            avg = self.open_cost / self.open_qty
            if (self.direction == "long" and price < avg) or (
                self.direction == "short" and price > avg
            ):
                self.adds_underwater += 1
        self.open_qty += qty
        self.open_cost += price * qty
        self.pos += qty
        self.add_fee(fee, frac)
        self.rows.append(row)

    def to_record(self, symbol: str) -> Record:
        rec: Record = {
            "symbol": symbol,
            "side": self.direction,
            "opened_at": self.opened_at,
            "closed_at": self.closed_at,
            "entry_price": self.open_cost / self.open_qty,
            "exit_price": self.close_cost / self.close_qty,
            "quantity": self.open_qty,
            "notional": self.open_cost,
            "adds_count": self.adds,
            "adds_underwater": self.adds_underwater,
            "first_entry_price": self.first_price,
            "_derived": set(_AGG_DERIVED),
            "_aggregated": True,
        }
        if self.fees_known:
            rec["fees"] = self.fees
            if self.realized_known:
                rec["realized_pnl"] = self.realized - self.fees
        return rec


def aggregate_fills(fills: list[Fill]) -> tuple[list[tuple[int, Record]], list[RowError]]:
    """Returns ([(first_row, record)], open-position warnings)."""
    ordered = sorted(fills, key=lambda f: (f.time, f.row))
    trips: dict[tuple[str, str], _Trip] = {}
    out: list[tuple[int, Record]] = []

    for f in ordered:
        key = (f.symbol, f.position_key)
        direction: Literal["long", "short"] = "long" if f.side == "BUY" else "short"
        trip = trips.get(key)
        if trip is None:
            trip = _Trip(direction, f.time, f.row, f.price)
            trip.open(f.price, f.qty, f.fee, 1.0, f.row)
            trips[key] = trip
            continue
        if direction == trip.direction:
            trip.open(f.price, f.qty, f.fee, 1.0, f.row)
            continue
        # closing fill
        close_q = min(f.qty, trip.pos)
        frac = close_q / f.qty
        trip.close_qty += close_q
        trip.close_cost += f.price * close_q
        trip.pos -= close_q
        trip.closed_at = f.time
        trip.add_fee(f.fee, frac)
        if f.realized is None:
            trip.realized_known = False
        else:
            trip.realized += f.realized
        trip.rows.append(f.row)
        if trip.pos <= _EPS * max(trip.open_qty, 1.0):
            out.append((trip.first_row, trip.to_record(f.symbol)))
            del trips[key]
            remainder = f.qty - close_q
            if remainder > _EPS * f.qty:
                new = _Trip(direction, f.time, f.row, f.price)
                new.open(f.price, remainder, f.fee, 1.0 - frac, f.row)
                trips[key] = new

    warnings = [
        RowError(
            row=t.first_row,
            field="quantity",
            code="open_position",
            message=f"{sym} {t.direction} position still open at end of file; not counted",
        )
        for (sym, _), t in trips.items()
    ]
    return out, warnings
