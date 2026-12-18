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


def _ordered_categories(dimension: Mapping[str, Any]) -> list[str]:
    """Returns the dimension's category codes in index order."""
    index = dimension["category"].get("index")
    if index is None:  # single-category dimension may omit index
        return list(dimension["category"]["label"])
    if isinstance(index, list):
        return list(index)
    return sorted(index, key=index.__getitem__)


def _expand_cells(raw_cells: Any, cell_count: int) -> list[Any]:
    """Returns ``cell_count`` cell values from a json-stat value or status: a dense list, a sparse {index: value} dict, or a single scalar.

    A missing (``None``) ``raw_cells`` gives ``cell_count`` Nones.
    """
    if raw_cells is None:
        return [None] * cell_count
    if isinstance(raw_cells, list):
        return raw_cells
    if isinstance(raw_cells, dict):
        cells: list[Any] = [None] * cell_count
        for position, cell in raw_cells.items():
            cells[int(position)] = cell
        return cells
    return [raw_cells] * cell_count


def to_records(dataset: Mapping[str, Any], *, codes: bool = False) -> list[dict[str, Any]]:
    """Returns a json-stat2 dataset as one dict per cell (long/tidy format).

    Columns are the dimension labels holding value labels, plus ``value``.
    A ``status`` column is added only when the dataset carries status symbols.

    :param dataset: The json-stat2 dataset.
    :param codes: Add a ``<label>_code`` column with the raw value code per dimension.
    """
    dimension_ids: list[str] = dataset["id"]
    sizes: list[int] = dataset["size"]
    cell_count = 1
    for size in sizes:
        cell_count *= size

    dimensions: list[_Dimension] = []
    for dimension_id in dimension_ids:
        dimension = dataset["dimension"][dimension_id]
        category_codes = _ordered_categories(dimension)
        labels = dimension["category"].get("label", {})
        dimensions.append(_Dimension(label=dimension.get("label", dimension_id), category_codes=category_codes, category_labels=labels))

    values = _expand_cells(dataset.get("value"), cell_count)
    statuses = _expand_cells(dataset.get("status"), cell_count) if "status" in dataset else None

    records: list[dict[str, Any]] = []
    for cell_position, category_positions in enumerate(product(*(range(len(dimension.category_codes)) for dimension in dimensions))):
        record: dict[str, Any] = {}
        for dimension, category_position in zip(dimensions, category_positions, strict=True):
            code = dimension.category_codes[category_position]
            record[dimension.label] = dimension.category_labels.get(code, code)
            if codes:
                record[f"{dimension.label}_code"] = code
        record["value"] = values[cell_position]
        if statuses is not None:
            record["status"] = statuses[cell_position]
        records.append(record)
    return records
