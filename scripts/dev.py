"""Run the API (port 8000) and the web dev server (port 5173) together. Ctrl+C stops both.

Usage (repo root): python scripts/dev.py      (or: make dev)
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if npm is None:
        print("npm not found: install Node.js LTS first", file=sys.stderr)
        return 1
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uv",
            "run",
            "uvicorn",
            "--factory",
            "quorum.api.main:create_app",
            "--reload",
            "--port",
            "8000",
        ],
        cwd=ROOT / "backend",
    )
    web = subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "web")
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
