"""Turn friendly selections into PxWeb v1 query JSON."""

from __future__ import annotations

import fnmatch
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from .errors import QueryError
from .models import TableMetadata, Variable

T = TypeVar("T")

Selection = str | int | Iterable[str | int]


@dataclass
class Resolved:
    """A selection for one variable: its ``variable``, and either explicit value ``codes`` or the first ``top`` values."""

    variable: Variable
    codes: list[str] | None = None
    top: int | None = None

    @property
    def count(self) -> int:
        """Returns how many values the selection covers."""
        return min(self.top, len(self.variable.values)) if self.top is not None else len(self.codes or ())

    def to_json(self) -> dict[str, Any]:
        """Returns the selection as one item of a PxWeb query."""
        if self.top is not None:
            return {"code": self.variable.code, "selection": {"filter": "top", "values": [str(self.top)]}}
        return {"code": self.variable.code, "selection": {"filter": "item", "values": list(self.codes or ())}}


def fold(text: str) -> str:
    """Returns ``text`` stripped, case-folded and without accents, so ' cas' and 'Čas' fold to the same text."""
    return "".join(char for char in unicodedata.normalize("NFKD", _strip_and_casefold(text)) if not unicodedata.combining(char))


def _strip_and_casefold(text: str) -> str:
    """Returns ``text`` stripped and case-folded."""
    return text.casefold().strip()


@dataclass(frozen=True)
class _Candidate(Generic[T]):
    """Something a key can match: an ``item`` with its ``code`` and ``label``."""

    item: T
    code: str
    label: str


def _matches(key: str, candidates: Iterable[_Candidate[T]]) -> list[T]:
    """Returns the items whose code or label matches ``key``, from the first tier that has any.

    Tiers, in order: code ignoring case, label ignoring case, code folded, label folded.
    """
    options = list(candidates)
    for normalise in (_strip_and_casefold, fold):
        normalised_key = normalise(key)
        for hits in (
            [option.item for option in options if normalise(option.code) == normalised_key],
            [option.item for option in options if normalise(option.label) == normalised_key],
        ):
            if hits:
                return list(dict.fromkeys(hits))
    return []


def _build_ambiguity_error(key: str, where: str, labels: Iterable[str]) -> QueryError:
    """Returns the error saying ``key`` matches several ``labels`` in ``where``."""
    return QueryError(f"{key!r} is ambiguous in {where}: matches {', '.join(repr(label) for label in labels)}")


def find_variable(metadata: TableMetadata, key: str) -> Variable:
    """Returns the variable whose code or label matches ``key`` (see ``_matches`` and "Folded match" in GLOSSARY.md).

    :raises QueryError: If no variable matches, or several do.
    """
    hits = _matches(key, (_Candidate(variable, variable.code, variable.text) for variable in metadata.variables))
    if len(hits) > 1:
        raise _build_ambiguity_error(key, repr(metadata.title), (variable.text for variable in hits))
    if hits:
        return hits[0]
    choices = ", ".join(repr(variable.text) for variable in metadata.variables)
    raise QueryError(f"Unknown variable {key!r}. Available: {choices}")


def _resolve_values(variable: Variable, wanted: Iterable[str | int]) -> list[str]:
    """Returns the value codes of ``variable`` that ``wanted`` selects, without duplicates.

    ``wanted`` holds codes, labels or glob patterns; an exact code or label wins over reading the text as a glob.
    """
    code_text_pairs = list(zip(variable.values, variable.value_texts, strict=True))
    selected_codes: list[str] = []
    for item in wanted:
        wanted_text = str(item)
        hits = _matches(wanted_text, (_Candidate(code, code, text) for code, text in code_text_pairs))
        if not hits and any(char in wanted_text for char in "*?["):
            pattern = fold(wanted_text)
            globbed = [
                code for code, text in code_text_pairs if any(fnmatch.fnmatchcase(fold(candidate), pattern) for candidate in (code, text))
            ]
            if not globbed:
                raise QueryError(f"Pattern {wanted_text!r} matches no value of {variable.text!r}")
            selected_codes.extend(globbed)
            continue
        if not hits:
            sample = ", ".join(repr(text) for text in variable.value_texts[:10])
            more = f" … ({len(variable.values)} total)" if len(variable.values) > 10 else ""
            raise QueryError(f"{wanted_text!r} is not a value of {variable.text!r}. Values: {sample}{more}")
        if len(hits) > 1:
            labels = variable.labels()
            raise _build_ambiguity_error(wanted_text, repr(variable.text), (labels[code] for code in hits))
        selected_codes.append(hits[0])
    return list(dict.fromkeys(selected_codes))  # dedupe, keep order


def resolve(metadata: TableMetadata, selections: Mapping[str, Selection] | None = None) -> list[Resolved]:
    """Returns one :class:`Resolved` per variable of ``metadata``; variables not mentioned select all their values.

    :param metadata: The table's metadata.
    :param selections: Maps a variable to a value code or label, a list of them, a glob pattern (``"20*"``),
        ``"*"`` for everything, or ``"top:N"`` (N >= 1) for the first N values in table order.
    :raises QueryError: If a selection matches no variable or value, or is ambiguous.
    """
    selections = dict(selections or {})
    chosen: dict[str, Resolved] = {}
    for key, selection in selections.items():
        variable = find_variable(metadata, key)
        if isinstance(selection, str) and selection.lower().startswith("top:"):
            try:
                top_count = int(selection[4:])
            except ValueError:
                raise QueryError(f"Bad top selection {selection!r}; use 'top:<N>'") from None
            if top_count < 1:
                raise QueryError(f"Bad top selection {selection!r}; use 'top:<N>' with N a positive integer")
            chosen[variable.code] = Resolved(variable, top=top_count)
            continue
        items = [selection] if isinstance(selection, (str, int)) else list(selection)
        if not items:
            raise QueryError(f"Empty selection for {variable.text!r}")
        chosen[variable.code] = Resolved(variable, codes=_resolve_values(variable, items))
    # Explicitly select everything else: otherwise PxWeb silently drops ("eliminates") those variables.
    return [chosen.get(variable.code) or Resolved(variable, codes=list(variable.values)) for variable in metadata.variables]


def cell_count(resolved: Sequence[Resolved]) -> int:
    """Returns the number of cells the query asks for."""
    total = 1
    for item in resolved:
        total *= item.count
    return total


def split(resolved: Sequence[Resolved], max_cells: int) -> list[list[Resolved]]:
    """Returns the query split into chunks of at most ``max_cells`` cells, by chunking the largest item dimension.

    :raises QueryError: If the query is over the limit and no dimension can be split.
    """
    if cell_count(resolved) <= max_cells:
        return [list(resolved)]
    candidates = [split_position for split_position, item in enumerate(resolved) if item.codes is not None and len(item.codes) > 1]
    if not candidates:
        raise QueryError(f"Query of {cell_count(resolved)} cells exceeds the server limit of {max_cells} and cannot be split")
    split_position = max(candidates, key=lambda position: len(resolved[position].codes or ()))
    codes = resolved[split_position].codes
    assert codes is not None  # guaranteed by the candidates filter
    rest = cell_count(resolved) // len(codes)
    per_chunk = max(1, max_cells // rest)
    chunks = []
    for start in range(0, len(codes), per_chunk):
        part = list(resolved)
        part[split_position] = Resolved(resolved[split_position].variable, codes=codes[start : start + per_chunk])
        chunks.extend(split(part, max_cells))
    return chunks
