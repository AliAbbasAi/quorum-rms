"""End-to-end: CSV -> python -m quorum.prop -> JSON PropResult."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from quorum.prop.__main__ import main
from quorum.schemas.prop import PropResult

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "data" / "synthetic" / "fixtures" / "revenge_n60_s7.csv"


def test_prop_cli_subprocess(tmp_path: Path) -> None:
    out = tmp_path / "prop.json"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "quorum.prop",
            str(FIXTURE),
            "--preset",
            "two_step_standard",
            "--size",
            "10000",
            "--balance",
            "10000",
            "--paths",
            "200",
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    r = PropResult.model_validate(json.loads(out.read_text(encoding="utf-8")))
    assert r.ruleset_id == "two_step_standard" and r.account_size == 10_000
    assert r.sizing == "return_scaled"
    assert r.data_origin == "synthetic"
    assert r.status in ("passed", "failed", "incomplete")
    assert r.ingestion is not None and r.ingestion.n_rows == 60


def test_prop_cli_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(FIXTURE), "--preset", "no_such_preset"]) == 2
    assert "rule set not found" in capsys.readouterr().err
    assert main([str(FIXTURE), "--sizing", "return_scaled"]) == 2
    assert main([str(FIXTURE), "--size", "-5"]) == 2
    assert main([str(FIXTURE), "--paths", "50"]) == 0
    assert json.loads(capsys.readouterr().out)["sizing"] == "raw_dollars"


def test_custom_yaml_ruleset(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    custom = tmp_path / "mine.yaml"
    custom.write_text(
        "id: mine\ndisplay_name: Mine\nversion: 1\naccount_size: 5000\n"
        "phases:\n  - name: only\n    profit_target_pct: 3\n"
        "limits:\n  max_loss_pct: 2\n",
        encoding="utf-8",
    )
    assert main([str(FIXTURE), "--preset", str(custom), "--balance", "10000", "--paths", "50"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["ruleset_id"] == "mine" and r["account_size"] == 5000
