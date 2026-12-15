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


def fold(s: str) -> str:
    """Returns ``s`` stripped, case-folded and without accents, so ' cas' and 'Čas' fold to the same text."""
    return "".join(c for c in unicodedata.normalize("NFKD", _strip_and_casefold(s)) if not unicodedata.combining(c))


def _strip_and_casefold(s: str) -> str:
    """Returns ``s`` stripped and case-folded."""
    return s.casefold().strip()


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
    for norm in (_strip_and_casefold, fold):
        k = norm(key)
        for hits in ([c.item for c in options if norm(c.code) == k], [c.item for c in options if norm(c.label) == k]):
            if hits:
                return list(dict.fromkeys(hits))
    return []


def _build_ambiguity_error(key: str, where: str, labels: Iterable[str]) -> QueryError:
    """Returns the error saying ``key`` matches several ``labels`` in ``where``."""
    return QueryError(f"{key!r} is ambiguous in {where}: matches {', '.join(repr(t) for t in labels)}")


def find_variable(meta: TableMetadata, key: str) -> Variable:
    """Returns the variable whose code or label matches ``key`` (see ``_matches`` and "Folded match" in GLOSSARY.md).

    :raises QueryError: If no variable matches, or several do.
    """
    hits = _matches(key, (_Candidate(v, v.code, v.text) for v in meta.variables))
    if len(hits) > 1:
        raise _build_ambiguity_error(key, repr(meta.title), (v.text for v in hits))
    if hits:
        return hits[0]
    choices = ", ".join(repr(v.text) for v in meta.variables)
    raise QueryError(f"Unknown variable {key!r}. Available: {choices}")


def _resolve_values(var: Variable, wanted: Iterable[str | int]) -> list[str]:
    """Returns the value codes of ``var`` that ``wanted`` selects, without duplicates.

    ``wanted`` holds codes, labels or glob patterns; an exact code or label wins over reading the text as a glob.
    """
    pairs = list(zip(var.values, var.value_texts, strict=True))
    out: list[str] = []
    for item in wanted:
        w = str(item)
        hits = _matches(w, (_Candidate(c, c, t) for c, t in pairs))
        if not hits and any(ch in w for ch in "*?["):
            pat = fold(w)
            globbed = [c for c, t in pairs if any(fnmatch.fnmatchcase(fold(s), pat) for s in (c, t))]
            if not globbed:
                raise QueryError(f"Pattern {w!r} matches no value of {var.text!r}")
            out.extend(globbed)
            continue
        if not hits:
            sample = ", ".join(repr(t) for t in var.value_texts[:10])
            more = f" … ({len(var.values)} total)" if len(var.values) > 10 else ""
            raise QueryError(f"{w!r} is not a value of {var.text!r}. Values: {sample}{more}")
        if len(hits) > 1:
            labels = var.labels()
            raise _build_ambiguity_error(w, repr(var.text), (labels[c] for c in hits))
        out.append(hits[0])
    return list(dict.fromkeys(out))  # dedupe, keep order


def resolve(meta: TableMetadata, selections: Mapping[str, Selection] | None = None) -> list[Resolved]:
    """Returns one :class:`Resolved` per variable of ``meta``; variables not mentioned select all their values.

    :param meta: The table's metadata.
    :param selections: Maps a variable to a value code or label, a list of them, a glob pattern (``"20*"``),
        ``"*"`` for everything, or ``"top:N"`` (N >= 1) for the first N values in table order.
    :raises QueryError: If a selection matches no variable or value, or is ambiguous.
    """
    selections = dict(selections or {})
    chosen: dict[str, Resolved] = {}
    for key, sel in selections.items():
        var = find_variable(meta, key)
        if isinstance(sel, str) and sel.lower().startswith("top:"):
            try:
                n = int(sel[4:])
            except ValueError:
                raise QueryError(f"Bad top selection {sel!r}; use 'top:<N>'") from None
            if n < 1:
                raise QueryError(f"Bad top selection {sel!r}; use 'top:<N>' with N a positive integer")
            chosen[var.code] = Resolved(var, top=n)
            continue
        items = [sel] if isinstance(sel, (str, int)) else list(sel)
        if not items:
            raise QueryError(f"Empty selection for {var.text!r}")
        chosen[var.code] = Resolved(var, codes=_resolve_values(var, items))
    # Explicitly select everything else: otherwise PxWeb silently drops ("eliminates") those variables.
    return [chosen.get(v.code) or Resolved(v, codes=list(v.values)) for v in meta.variables]


def cell_count(resolved: Sequence[Resolved]) -> int:
    """Returns the number of cells the query asks for."""
    n = 1
    for r in resolved:
        n *= r.count
    return n


def split(resolved: Sequence[Resolved], max_cells: int) -> list[list[Resolved]]:
    """Returns the query split into chunks of at most ``max_cells`` cells, by chunking the largest item dimension.

    :raises QueryError: If the query is over the limit and no dimension can be split.
    """
    if cell_count(resolved) <= max_cells:
        return [list(resolved)]
    candidates = [i for i, r in enumerate(resolved) if r.codes is not None and len(r.codes) > 1]
    if not candidates:
        raise QueryError(f"Query of {cell_count(resolved)} cells exceeds the server limit of {max_cells} and cannot be split")
    i = max(candidates, key=lambda j: len(resolved[j].codes or ()))
    codes = resolved[i].codes
    assert codes is not None  # guaranteed by the candidates filter
    rest = cell_count(resolved) // len(codes)
    per_chunk = max(1, max_cells // rest)
    chunks = []
    for start in range(0, len(codes), per_chunk):
        part = list(resolved)
        part[i] = Resolved(resolved[i].variable, codes=codes[start : start + per_chunk])
        chunks.extend(split(part, max_cells))
    return chunks
