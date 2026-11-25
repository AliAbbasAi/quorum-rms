"""SCHEMA.md §5: no numeric field may leave the backend outside `Measured`.

Walks every field of the report model tree. A numeric annotation (int/float)
is allowed only inside `Measured` (and its CI) or on the whitelisted counts.
"""

from __future__ import annotations

import types
from typing import Any, Union, get_args, get_origin

from pydantic import BaseModel

from quorum.schemas.measured import Measured
from quorum.schemas.report import Report

WHITELIST = {
    "Report.n_trades",
    "Report.n_excluded_forced",
    "IngestionSummary.n_rows",
    "IngestionSummary.n_valid_rows",
    "RowError.row",  # source row number: an identifier, not a metric
}
NUMERIC = (int, float)


def _leaf_types(annotation: Any) -> list[Any]:
    origin = get_origin(annotation)
    if origin in (Union, types.UnionType, list, dict, tuple, set, frozenset):
        out: list[Any] = []
        for arg in get_args(annotation):
            out.extend(_leaf_types(arg))
        return out
    if origin is not None and str(origin) == "typing.Literal":
        return []
    return [annotation]


def numeric_violations(model: type[BaseModel], seen: set[type] | None = None) -> list[str]:
    seen = seen if seen is not None else set()
    if model in seen or issubclass(model, Measured):
        return []
    seen.add(model)
    bad: list[str] = []
    for name, field in model.model_fields.items():
        path = f"{model.__name__}.{name}"
        for leaf in _leaf_types(field.annotation):
            if isinstance(leaf, type) and issubclass(leaf, BaseModel):
                bad.extend(numeric_violations(leaf, seen))
            elif leaf in NUMERIC and leaf is not bool and path not in WHITELIST:
                bad.append(path)
    return bad


def test_report_has_no_bare_numbers() -> None:
    assert numeric_violations(Report) == []


def test_detector_catches_bare_float() -> None:
    class Leaky(BaseModel):
        score: float | None
        nested: list[dict[str, int]]

    assert sorted(numeric_violations(Leaky)) == ["Leaky.nested", "Leaky.score"]
