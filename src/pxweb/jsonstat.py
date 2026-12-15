"""Minimal json-stat2 dataset -> records conversion."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from itertools import product
from typing import Any


@dataclass(frozen=True)
class _Dimension:
    """A dimension's ``label``, its ``category_codes`` in index order and its ``category_labels`` by code."""

    label: str
    category_codes: list[str]
    category_labels: Mapping[str, str]


def _ordered_categories(dim: Mapping[str, Any]) -> list[str]:
    """Returns the dimension's category codes in index order."""
    index = dim["category"].get("index")
    if index is None:  # single-category dimension may omit index
        return list(dim["category"]["label"])
    if isinstance(index, list):
        return list(index)
    return sorted(index, key=index.__getitem__)


def _expand_cells(obj: Any, n: int) -> list[Any]:
    """Returns ``n`` cell values from a json-stat value or status: a dense list, a sparse {index: v} dict, or a single scalar.

    A missing (``None``) ``obj`` gives ``n`` Nones.
    """
    if obj is None:
        return [None] * n
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        out: list[Any] = [None] * n
        for k, v in obj.items():
            out[int(k)] = v
        return out
    return [obj] * n


def to_records(dataset: Mapping[str, Any], *, codes: bool = False) -> list[dict[str, Any]]:
    """Returns a json-stat2 dataset as one dict per cell (long/tidy format).

    Columns are the dimension labels holding value labels, plus ``value``.
    A ``status`` column is added only when the dataset carries status symbols.

    :param dataset: The json-stat2 dataset.
    :param codes: Add a ``<label>_code`` column with the raw value code per dimension.
    """
    ids: list[str] = dataset["id"]
    sizes: list[int] = dataset["size"]
    n = 1
    for s in sizes:
        n *= s

    dims: list[_Dimension] = []
    for dim_id in ids:
        dim = dataset["dimension"][dim_id]
        cats = _ordered_categories(dim)
        labels = dim["category"].get("label", {})
        dims.append(_Dimension(label=dim.get("label", dim_id), category_codes=cats, category_labels=labels))

    values = _expand_cells(dataset.get("value"), n)
    statuses = _expand_cells(dataset.get("status"), n) if "status" in dataset else None

    records: list[dict[str, Any]] = []
    for i, combo in enumerate(product(*(range(len(d.category_codes)) for d in dims))):
        rec: dict[str, Any] = {}
        for dim, j in zip(dims, combo, strict=True):
            code = dim.category_codes[j]
            rec[dim.label] = dim.category_labels.get(code, code)
            if codes:
                rec[f"{dim.label}_code"] = code
        rec["value"] = values[i]
        if statuses is not None:
            rec["status"] = statuses[i]
        records.append(rec)
    return records
