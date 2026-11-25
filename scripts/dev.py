"""Run the API (port 8000) and the web dev server (port 5173) together. Ctrl+C stops both.

Usage (repo root): python scripts/dev.py      (or: make dev)
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    # A terminal opened before Node was installed has a stale PATH: fall back to the
    # standard install location so the app still starts.
    default_npm = Path(r"C:\Program Files\nodejs\npm.cmd")
    npm = (
        shutil.which("npm")
        or shutil.which("npm.cmd")
        or (str(default_npm) if default_npm.exists() else None)
    )
    if npm is None:
        print("npm not found: install Node.js LTS first", file=sys.stderr)
        return 1
    # Prefer the backend's own virtual environment (created by `make setup` / `uv sync`):
    # it works from any terminal, whether or not `uv` is on that terminal's PATH.
    venv_py = (
        ROOT / "backend" / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    if venv_py.exists():
        runner = [str(venv_py), "-m"]
    elif shutil.which("uv"):
        runner = ["uv", "run"]
    else:
        print(
            "backend environment missing: run `make setup` (or `cd backend; uv sync`)",
            file=sys.stderr,
        )
        return 1
    api = subprocess.Popen(
        [
            *runner,
            "uvicorn",
            "--factory",
            "quorum.api.main:create_app",
            "--reload",
            "--port",
            "8000",
        ],
        cwd=ROOT / "backend",
    )
    env = dict(os.environ)
    env["PATH"] = str(Path(npm).parent) + os.pathsep + env.get("PATH", "")
    web = subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "web", env=env)
    print("API http://127.0.0.1:8000  ·  web http://localhost:5173  (Ctrl+C to stop)")
    try:
        return web.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        for p in (web, api):
            p.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
