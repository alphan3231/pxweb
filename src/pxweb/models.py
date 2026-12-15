"""Data models for PxWeb v1 responses."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TableInfo:
    """One entry of a database listing."""

    id: str
    text: str
    type: str = "t"
    updated: str | None = None

    @classmethod
    def from_json(cls, d: Mapping[str, Any]) -> TableInfo:
        """Returns the entry read from one item of a PxWeb listing response."""
        return cls(id=d["id"], text=d.get("text", ""), type=d.get("type", "t"), updated=d.get("updated"))


@dataclass(frozen=True)
class Variable:
    """A table dimension: a code plus its values and their human-readable labels."""

    code: str
    text: str
    values: tuple[str, ...]
    value_texts: tuple[str, ...]
    elimination: bool = False
    time: bool = False

    @classmethod
    def from_json(cls, d: Mapping[str, Any]) -> Variable:
        """Returns the variable read from one item of a PxWeb metadata response."""
        values = tuple(d.get("values", ()))
        return cls(
            code=d["code"],
            text=d.get("text", d["code"]),
            values=values,
            value_texts=tuple(d.get("valueTexts", values)),
            elimination=bool(d.get("elimination", False)),
            time=bool(d.get("time", False)),
        )

    def labels(self) -> dict[str, str]:
        """Returns a mapping from each value code to its label."""
        return dict(zip(self.values, self.value_texts, strict=True))


@dataclass(frozen=True)
class TableMetadata:
    """A table's metadata: its title and its Variables."""

    title: str
    variables: tuple[Variable, ...] = field(default_factory=tuple)

    @classmethod
    def from_json(cls, d: Mapping[str, Any]) -> TableMetadata:
        """Returns the metadata read from a PxWeb metadata response."""
        return cls(title=d.get("title", ""), variables=tuple(Variable.from_json(v) for v in d.get("variables", ())))

    @property
    def size(self) -> int:
        """Returns the number of cells in the full table."""
        n = 1
        for v in self.variables:
            n *= len(v.values)
        return n


@dataclass(frozen=True)
class ServerLimits:
    """What the server allows: the most cells per request, and the rate limit.

    Fields: ``cell_limit`` is the most cells one request may ask for, and ``max_calls`` is the most requests
    allowed per ``time_window`` seconds.
    """

    cell_limit: int
    max_calls: int
    time_window: float

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> ServerLimits:
        """Returns the limits read from a PxWeb ``?config`` response; keys it lacks fall back to :data:`DEFAULT_LIMITS`."""
        d = DEFAULT_LIMITS
        return cls(
            cell_limit=int(cfg.get("maxCells") or cfg.get("maxValues") or d.cell_limit),
            max_calls=int(cfg.get("maxCalls", d.max_calls)),
            time_window=float(cfg.get("timeWindow", d.time_window)),
        )


DEFAULT_LIMITS = ServerLimits(cell_limit=100_000, max_calls=30, time_window=10.0)
