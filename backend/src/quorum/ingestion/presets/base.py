"""Preset definitions. A round-trip preset is an alias table plus value conventions."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from quorum.ingestion.mapping import DEFAULT_SIDE_VALUES, ColumnMapping, Record
from quorum.schemas.canonical import InstrumentType

# Mutates the typed record using the raw row; may raise ValueError to reject the row.
PostProcess = Callable[[Record, Mapping[str, str]], None]


@dataclass(frozen=True)
class RoundTripPreset:
    id: str
    aliases: Mapping[str, tuple[str, ...]]
    detect_fields: frozenset[str]
    instrument_type: InstrumentType
    side_values: Mapping[str, list[str]] = field(
        default_factory=lambda: {k: list(v) for k, v in DEFAULT_SIDE_VALUES.items()}
    )
    datetime_format: str | None = None
    timezone: str = "UTC"
    allow_missing: frozenset[str] = frozenset()
    warnings: tuple[str, ...] = ()
    postprocess: PostProcess | None = None

    def resolve(self, headers: Sequence[str]) -> dict[str, str]:
        present = set(headers)
        out: dict[str, str] = {}
        for fld, names in self.aliases.items():
            for name in names:
                if name in present:
                    out[fld] = name
                    break
        return out

    def matches(self, headers: Sequence[str]) -> bool:
        return self.detect_fields <= set(self.resolve(headers))

    def mapping(self, headers: Sequence[str], timezone: str | None = None) -> ColumnMapping:
        return ColumnMapping(
            preset=self.id,
            columns=self.resolve(headers),
            timezone=timezone or self.timezone,
            datetime_format=self.datetime_format,
            side_values={
                "long": list(self.side_values["long"]),
                "short": list(self.side_values["short"]),
            },
        )
