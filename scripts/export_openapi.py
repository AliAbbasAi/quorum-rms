"""Write the API's OpenAPI schema to a file (input for web/src/api/schema.d.ts).

Usage (from backend/): uv run python ../scripts/export_openapi.py ../web/openapi.json
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from quorum.api.main import create_app


def main() -> None:
    out = Path(sys.argv[1])
    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(
            db_url=f"sqlite:///{Path(tmp, 'schema.sqlite').as_posix()}",
            uploads_dir=Path(tmp, "uploads"),
        )
        out.write_text(json.dumps(app.openapi(), indent=1), encoding="utf-8")
        app.state.db.engine.dispose()
    print(out)


if __name__ == "__main__":
    main()
