"""Load and validate prop rule sets (YAML, PROP_RULES.md §2)."""

from __future__ import annotations

from pathlib import Path

import yaml

from quorum.schemas.prop import RuleSet

PRESET_DIR = Path(__file__).parent / "presets"


def preset_ids() -> list[str]:
    return sorted(p.stem for p in PRESET_DIR.glob("*.yaml"))


def load_ruleset(source: str | Path, account_size: float | None = None) -> RuleSet:
    """Load a preset by id or a YAML file by path; optionally override the account size."""
    path = Path(source)
    if not path.suffix:
        path = PRESET_DIR / f"{source}.yaml"
    if not path.exists():
        raise FileNotFoundError(
            f"rule set not found: {source} (presets: {', '.join(preset_ids())})"
        )
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: expected a mapping at top level")
    if account_size is not None:
        data["account_size"] = account_size
    return RuleSet.model_validate(data)
