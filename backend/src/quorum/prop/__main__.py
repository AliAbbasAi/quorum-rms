"""CLI: python -m quorum.prop path/to.csv --preset two_step_standard --size 10000 [--balance N]

Replays the history against a prop rule set and prints a JSON PropResult
(pass/fail, breach, attribution, pass probability). --preset takes a preset id
or a path to a custom rule-set YAML. On an import failure, prints the row-level
errors as JSON to stderr and exits 2.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from quorum import rules
from quorum.engine.prop.evaluator import evaluate
from quorum.engine.prop.ruleset import load_ruleset, preset_ids
from quorum.ingestion.errors import IngestError
from quorum.ingestion.ingest import ingest_csv
from quorum.ingestion.mapping import ColumnMapping
from quorum.ingestion.presets import ALL_PRESET_IDS
from quorum.schemas.report import IngestionSummary


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="python -m quorum.prop", description=__doc__)
    ap.add_argument("csv", type=Path, help="trade history CSV")
    ap.add_argument(
        "--preset",
        default="two_step_standard",
        help=f"rule set id ({', '.join(preset_ids())}) or path to a YAML file",
    )
    ap.add_argument("--size", type=float, help="evaluation account size (default: preset's)")
    ap.add_argument("--balance", type=float, help="your starting balance (enables return scaling)")
    ap.add_argument("--sizing", choices=["auto", "return_scaled", "raw_dollars"], default="auto")
    ap.add_argument("--csv-preset", choices=ALL_PRESET_IDS, help="CSV format; skips detection")
    ap.add_argument("--mapping", type=Path, help="JSON ColumnMapping for unknown formats")
    ap.add_argument("--timezone", help="IANA zone for naive CSV timestamps (default UTC)")
    ap.add_argument("--paths", type=int, default=rules.PROP_MC_PATHS)
    ap.add_argument("--seed", type=int, default=rules.DEFAULT_SEED)
    ap.add_argument("--out", type=Path, help="write JSON here instead of stdout")
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    for name in ("size", "balance"):
        v = getattr(args, name)
        if v is not None and v <= 0:
            print(f"--{name} must be positive", file=sys.stderr)
            return 2
    try:
        rs = load_ruleset(args.preset, account_size=args.size)
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    mapping = None
    if args.mapping:
        mapping = ColumnMapping.model_validate_json(args.mapping.read_text(encoding="utf-8"))
    try:
        res = ingest_csv(
            args.csv,
            preset=args.csv_preset,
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

    sizing = None if args.sizing == "auto" else args.sizing
    if sizing == "return_scaled" and res.session.account.starting_balance is None:
        print("--sizing return_scaled needs --balance (or a mapping balance)", file=sys.stderr)
        return 2
    summary = IngestionSummary(
        preset=res.preset,
        n_rows=res.n_rows,
        n_valid_rows=res.n_valid_rows,
        row_errors=res.errors[:200],
        row_warnings=res.row_warnings[:200],
    )
    result = evaluate(
        res.session, rs, sizing=sizing, seed=args.seed, paths=args.paths, ingestion=summary
    )
    result.notes.extend(res.warnings)
    text = result.model_dump_json(indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
