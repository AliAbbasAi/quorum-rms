"""End-to-end: CSV file -> CLI -> JSON report validated against the Report contract."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from quorum.report.__main__ import main
from quorum.report.build import SYNTHETIC_WARNING, build_report
from quorum.schemas.report import Report
from quorum.synthetic import SynthConfig, generate_session

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "data" / "synthetic" / "fixtures" / "revenge_n60_s7.csv"


def _walk_numbers(node: object, path: str = "") -> list[str]:
    """Paths of numeric JSON values that are not inside a Measured or whitelisted."""
    bad: list[str] = []
    if isinstance(node, dict):
        if {"value", "unit", "kind", "provenance", "status"} <= node.keys():
            return []  # a Measured object
        for k, v in node.items():
            bad += _walk_numbers(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            bad += _walk_numbers(v, f"{path}[{i}]")
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        allowed = path.endswith(
            (".n_trades", ".n_excluded_forced", ".n_rows", ".n_valid_rows", ".row")
        )
        if not allowed:
            bad.append(path)
    return bad


def test_cli_subprocess_on_synthetic_csv(tmp_path: Path) -> None:
    out = tmp_path / "report.json"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "quorum.report",
            str(FIXTURE),
            "--balance",
            "10000",
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    data = json.loads(out.read_text(encoding="utf-8"))
    report = Report.model_validate(data)
    assert report.data_origin == "synthetic"
    assert report.warnings[0] == SYNTHETIC_WARNING
    assert report.n_trades == 60
    assert report.ingestion is not None and report.ingestion.preset == "generic_roundtrip"
    assert [m.id for m in report.behavioral][:3] == ["F01", "F02", "F03"]
    assert len(report.systematic) == 14 and len(report.indices) == 11
    assert _walk_numbers(data) == []
    every = [r.measured for r in [*report.behavioral, *report.indices, *report.systematic]]
    assert all(m.data_origin == "synthetic" for m in every)
    assert all(m.rules_version == "rules-2026.11.1" for m in every)


def test_cli_stdout_and_import_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(FIXTURE)]) == 0
    assert json.loads(capsys.readouterr().out)["n_trades"] == 60

    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    assert main([str(bad)]) == 2
    assert "could not find a table" in json.loads(capsys.readouterr().err)["error"]  # D-035
    assert main([str(tmp_path / "missing.csv")]) == 2


def test_report_is_deterministic_for_same_input() -> None:
    s = generate_session(SynthConfig(n_trades=100, seed=9))
    a = build_report(s).model_dump(exclude={"generated_at"})
    b = build_report(s).model_dump(exclude={"generated_at"})
    assert a == b


def test_500_trade_report_under_3_seconds() -> None:
    # PRD §6: report generation for 500 trades < 3 s (excluding LLM calls).
    s = generate_session(
        SynthConfig(n_trades=500, seed=2, with_tags=True, patterns=frozenset({"revenge"}))
    )
    start = time.perf_counter()
    build_report(s)
    elapsed = time.perf_counter() - start
    assert elapsed < 3.0, f"{elapsed:.2f}s"
