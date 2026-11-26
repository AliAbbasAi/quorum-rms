"""Run the API (port 8000) and the web dev server (port 5173) together. Ctrl+C stops both.

Usage (repo root): python scripts/dev.py      (or: make dev)
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Windows: uvicorn's reloader stops its worker with a console Ctrl+C event, which reached every
# process in this console (the web dev server and this script) and stopped them. The API runs in
# its own hidden console (output forwarded here); the web server in its own process group.
GROUP = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {}
OWN_CONSOLE = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def forward(p: subprocess.Popen[bytes]) -> None:
    assert p.stdout is not None
    for line in iter(p.stdout.readline, b""):
        sys.stdout.write(line.decode("utf-8", "replace"))
        sys.stdout.flush()


def stop(p: subprocess.Popen[bytes]) -> None:
    if p.poll() is not None:
        return
    if os.name == "nt":  # npm.cmd -> node: kill the whole tree
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        p.terminate()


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
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        **OWN_CONSOLE,  # type: ignore[call-overload]
    )
    threading.Thread(target=forward, args=(api,), daemon=True).start()
    env = dict(os.environ)
    env["PATH"] = str(Path(npm).parent) + os.pathsep + env.get("PATH", "")

    def start_web() -> subprocess.Popen[bytes]:
        return subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "web", env=env, **GROUP)  # type: ignore[call-overload]

    web = start_web()
    print("API http://127.0.0.1:8000  ·  web http://localhost:5173  (Ctrl+C to stop)")
    try:
        while True:
            time.sleep(1)
            if web.poll() is not None:  # restart the web server if it ever stops
                print("web dev server stopped; restarting", file=sys.stderr)
                web = start_web()
            if api.poll() is not None:
                print("API stopped", file=sys.stderr)
                return api.returncode or 1
    except KeyboardInterrupt:
        return 0
    finally:
        for p in (web, api):
            stop(p)


if __name__ == "__main__":
    raise SystemExit(main())
