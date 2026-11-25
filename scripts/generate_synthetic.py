"""Generate seeded synthetic trade journals (development/test data only).

Usage (from backend/):
    uv run python ../scripts/generate_synthetic.py --patterns revenge --n 200 --seed 1
    uv run python ../scripts/generate_synthetic.py --all --out ../data/synthetic

Writes a generic round-trip CSV (canonical column names plus a data_origin
column = "synthetic") so the file goes through the same ingestion path as a
real export. Output is gitignored except data/synthetic/fixtures/.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from quorum.schemas.canonical import CanonicalSession
from quorum.synthetic import ALL_PATTERNS, Pattern, SynthConfig, generate_session

COLUMNS = [
    "trade_id",
    "symbol",
    "side",
    "opened_at",
    "closed_at",
    "entry_price",
    "exit_price",
    "quantity",
    "fees",
    "realized_pnl",
    "stop_price",
    "adds_count",
    "adds_underwater",
    "setup_tag",
]


def session_to_frame(session: CanonicalSession) -> pd.DataFrame:
    rows = []
    for t in session.trades:
        row = {c: getattr(t, c) for c in COLUMNS}
        row["opened_at"] = t.opened_at.strftime("%Y-%m-%d %H:%M:%S")
        row["closed_at"] = t.closed_at.strftime("%Y-%m-%d %H:%M:%S")
        row["data_origin"] = "synthetic"
        rows.append(row)
    return pd.DataFrame(rows, columns=[*COLUMNS, "data_origin"])


def write(cfg: SynthConfig, out_dir: Path) -> Path:
    session = generate_session(cfg)
    tag = "-".join(sorted(cfg.patterns)) or "clean"
    path = out_dir / f"{tag}_n{cfg.n_trades}_s{cfg.seed}.csv"
    out_dir.mkdir(parents=True, exist_ok=True)
    session_to_frame(session).to_csv(path, index=False, float_format="%.8f", lineterminator="\n")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--patterns", nargs="*", default=[], choices=list(ALL_PATTERNS))
    ap.add_argument("--all", action="store_true", help="one file per pattern plus clean")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", type=Path, default=Path("../data/synthetic"))
    args = ap.parse_args()

    sets: list[frozenset[Pattern]]
    if args.all:
        sets = [frozenset(), *(frozenset([p]) for p in ALL_PATTERNS)]
    else:
        sets = [frozenset(args.patterns)]
    for patterns in sets:
        path = write(SynthConfig(n_trades=args.n, seed=args.seed, patterns=patterns), args.out)
        print(path)


if __name__ == "__main__":
    main()
