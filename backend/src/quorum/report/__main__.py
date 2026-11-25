"""CLI: python -m quorum.report path/to.csv [--preset ID] [--balance N] [--timezone TZ]

Prints a JSON report (every number a Measured object) to stdout, or to --out.
On an import failure, prints the row-level errors as JSON to stderr and exits 2.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from quorum import rules
from quorum.ingestion.errors import IngestError
from quorum.ingestion.ingest import ingest_csv
from quorum.ingestion.mapping import ColumnMapping
from quorum.ingestion.presets import ALL_PRESET_IDS
from quorum.report.build import build_report
from quorum.schemas.report import IngestionSummary


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="python -m quorum.report", description=__doc__)
    ap.add_argument("csv", type=Path, help="trade history CSV")
    ap.add_argument("--preset", choices=ALL_PRESET_IDS, help="skip auto-detection")
    ap.add_argument("--balance", type=float, help="starting balance (enables equity metrics)")
    ap.add_argument("--timezone", help="IANA zone for naive timestamps (default UTC)")
    ap.add_argument("--mapping", type=Path, help="JSON ColumnMapping for unknown formats")
    ap.add_argument("--seed", type=int, default=rules.DEFAULT_SEED)
    ap.add_argument("--out", type=Path, help="write JSON here instead of stdout")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.balance is not None and args.balance <= 0:
        print("--balance must be positive", file=sys.stderr)
        return 2
    mapping = None
    if args.mapping:
        mapping = ColumnMapping.model_validate_json(args.mapping.read_text(encoding="utf-8"))
    try:
        result = ingest_csv(
            args.csv,
            preset=args.preset,
            mapping=mapping,
            timezone=args.timezone,
            starting_balance=args.balance,
        )
    except IngestError as exc:
        payload = {"error": str(exc), "row_errors": [e.model_dump() for e in exc.errors[:200]]}
        print(json.dumps(payload, indent=2), file=sys.stderr)
        return 2
    except FileNotFoundError:
        print(f"file not found: {args.csv}", file=sys.stderr)
        return 2

    summary = IngestionSummary(
        preset=result.preset,
        n_rows=result.n_rows,
        n_valid_rows=result.n_valid_rows,
        row_errors=result.errors[:200],
        row_warnings=result.row_warnings[:200],
    )
    report = build_report(
        result.session, seed=args.seed, warnings=result.warnings, ingestion=summary
    )
    text = report.model_dump_json(indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
