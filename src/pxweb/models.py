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
    def from_json(cls, data: Mapping[str, Any]) -> TableInfo:
        """Returns the entry read from one item of a PxWeb listing response."""
        return cls(id=data["id"], text=data.get("text", ""), type=data.get("type", "t"), updated=data.get("updated"))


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
    def from_json(cls, data: Mapping[str, Any]) -> Variable:
        """Returns the variable read from one item of a PxWeb metadata response."""
        values = tuple(data.get("values", ()))
        return cls(
            code=data["code"],
            text=data.get("text", data["code"]),
            values=values,
            value_texts=tuple(data.get("valueTexts", values)),
            elimination=bool(data.get("elimination", False)),
            time=bool(data.get("time", False)),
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
    def from_json(cls, data: Mapping[str, Any]) -> TableMetadata:
        """Returns the metadata read from a PxWeb metadata response."""
        return cls(title=data.get("title", ""), variables=tuple(Variable.from_json(variable) for variable in data.get("variables", ())))

    @property
    def size(self) -> int:
        """Returns the number of cells in the full table."""
        cell_count = 1
        for variable in self.variables:
            cell_count *= len(variable.values)
        return cell_count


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
    def from_config(cls, config: Mapping[str, Any]) -> ServerLimits:
        """Returns the limits read from a PxWeb ``?config`` response; keys it lacks fall back to :data:`DEFAULT_LIMITS`."""
        defaults = DEFAULT_LIMITS
        return cls(
            cell_limit=int(config.get("maxCells") or config.get("maxValues") or defaults.cell_limit),
            max_calls=int(config.get("maxCalls", defaults.max_calls)),
            time_window=float(config.get("timeWindow", defaults.time_window)),
        )


DEFAULT_LIMITS = ServerLimits(cell_limit=100_000, max_calls=30, time_window=10.0)
