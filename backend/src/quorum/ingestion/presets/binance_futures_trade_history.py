"""Binance USD-M futures "Trade History" export (individual fills).

UNVERIFIED: header aliases follow known export layouts, e.g.
  Date(UTC), Symbol, Side, Price, Quantity, Amount, Fee, Realized Profit
  Uid, Time(UTC), Symbol, Side, Price, Quantity, Amount, Fee, Fee Coin,
  Realized Profit, Buyer, Maker, Trade ID, Order ID, Quote Asset, Position Side
Conventions assumed:
- "Realized Profit" is gross of fees; net = realized - fees.
- Fees in a coin other than the quote asset (e.g. BNB) are treated as unknown.
- Hedge mode (Position Side LONG/SHORT) is tracked per position side.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from quorum.ingestion.aggregate import Fill
from quorum.ingestion.errors import RowError
from quorum.ingestion.parse import get_tz, parse_datetime, parse_number

ID = "binance_futures_trade_history"
INSTRUMENT_TYPE = "perp"
WARNINGS = (f"{ID} preset is unverified against a real export",)
_QUOTES = ("USDT", "USDC", "BUSD", "FDUSD", "USD")

ALIASES: dict[str, tuple[str, ...]] = {
    "time": ("date(utc)", "time(utc)", "date (utc)", "time (utc)", "time", "date"),
    "symbol": ("symbol",),
    "side": ("side",),
    "price": ("price",),
    "quantity": ("quantity", "qty", "executed"),
    "fee": ("fee", "commission"),
    "fee_coin": ("fee coin", "fee asset", "commission asset"),
    "realized": ("realized profit", "realized pnl", "realizedpnl"),
    "quote": ("quote asset",),
    "position_side": ("position side", "positionside"),
}
DETECT = ("time", "symbol", "side", "price", "quantity", "realized")


def resolve(headers: Sequence[str]) -> dict[str, str]:
    present = set(headers)
    out: dict[str, str] = {}
    for key, names in ALIASES.items():
        for name in names:
            if name in present:
                out[key] = name
                break
    return out


def matches(headers: Sequence[str]) -> bool:
    cols = resolve(headers)
    return all(k in cols for k in DETECT)


def _quote_of(symbol: str, explicit: str) -> str:
    if explicit:
        return explicit.upper()
    for q in _QUOTES:
        if symbol.endswith(q):
            return q
    return ""


def parse_fill(
    row: Mapping[str, str], row_no: int, cols: Mapping[str, str], timezone: str = "UTC"
) -> tuple[Fill | None, list[RowError]]:
    def cell(key: str) -> str:
        return (row.get(cols[key]) or "").strip() if key in cols else ""

    errs: list[RowError] = []
    try:
        time = parse_datetime(cell("time"), None, get_tz(timezone))
    except ValueError as exc:
        errs.append(RowError(row=row_no, field="time", code="bad_datetime", message=str(exc)))
    symbol = cell("symbol").upper()
    if not symbol:
        errs.append(RowError(row=row_no, field="symbol", code="missing_value", message="empty"))
    side = cell("side").upper()
    if side not in ("BUY", "SELL"):
        errs.append(
            RowError(
                row=row_no, field="side", code="bad_side", message=f"unknown side {cell('side')!r}"
            )
        )
    nums: dict[str, float] = {}
    for key in ("price", "quantity"):
        try:
            nums[key] = parse_number(cell(key))
            if nums[key] <= 0:
                raise ValueError(f"{key} must be positive")
        except ValueError as exc:
            errs.append(RowError(row=row_no, field=key, code="bad_number", message=str(exc)))
    if errs:
        return None, errs

    fee: float | None = None
    raw_fee = cell("fee")
    if raw_fee:
        try:
            fee = abs(parse_number(raw_fee))
            coin = cell("fee_coin").upper() or "".join(ch for ch in raw_fee if ch.isalpha()).upper()
            quote = _quote_of(symbol, cell("quote"))
            if coin and quote and coin != quote:
                fee = None  # fee paid in another asset: not convertible here
        except ValueError:
            fee = None
    realized: float | None = None
    if cell("realized"):
        try:
            realized = parse_number(cell("realized"))
        except ValueError:
            realized = None
    pos_side = cell("position_side").upper()
    return (
        Fill(
            row=row_no,
            time=time,
            symbol=symbol,
            side="BUY" if side == "BUY" else "SELL",
            price=nums["price"],
            qty=nums["quantity"],
            fee=fee,
            realized=realized,
            position_key="" if pos_side in ("", "BOTH") else pos_side,
        ),
        [],
    )
