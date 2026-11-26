"""Pre-download Binance USD-M candles into the local cache (D-031, SIM_SPEC_V2 §2).

The backtester fetches what it needs on first use; this fills the cache ahead of time so starting a
session and scrolling back never waits on the network. Public endpoints, no API key.

    uv run python ../scripts/download_history.py               # 15m, 1h, 4h, 1d from 2019-09
    uv run python ../scripts/download_history.py --with-1m --from 2023-01-01   # also 1m (large)
"""

from __future__ import annotations

import argparse
import time
from datetime import UTC, datetime

from quorum import rules
from quorum.market.cache import load_bars


def month_starts(a: datetime, b: datetime) -> list[datetime]:
    out, y, m = [], a.year, a.month
    while datetime(y, m, 1, tzinfo=UTC) < b:
        out.append(datetime(y, m, 1, tzinfo=UTC))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--from", dest="start", default="2019-09-01")
    ap.add_argument("--to", dest="end", default=None, help="default: today")
    ap.add_argument("--symbols", nargs="+", default=list(rules.SIM_SYMBOLS))
    ap.add_argument(
        "--with-1m", action="store_true", help="also 1-minute candles (~25 MB/symbol/year)"
    )
    a = ap.parse_args()
    start = datetime.fromisoformat(a.start).replace(tzinfo=UTC)
    end = datetime.fromisoformat(a.end).replace(tzinfo=UTC) if a.end else datetime.now(UTC)
    tfs = ["15m", "1h", "4h", "1d"] + (["1m"] if a.with_1m else [])
    for sym in a.symbols:
        for tf in tfs:
            months = month_starts(start, end)
            t0 = time.time()
            n = 0
            for i, m in enumerate(months):
                nxt = months[i + 1] if i + 1 < len(months) else end
                b = load_bars(sym, tf, int(m.timestamp() * 1000), int(nxt.timestamp() * 1000))
                n += len(b)
            print(f"{sym} {tf}: {n:,} candles cached ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
