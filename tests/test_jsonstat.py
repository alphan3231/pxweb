from typing import Any

from pxweb.jsonstat import to_records


def build_dataset(**overrides: Any) -> dict[str, Any]:
    """Returns a 2x2 json-stat2 dataset, with ``overrides`` overriding its top-level keys."""
    dataset = {
        "id": ["A", "B"],
        "size": [2, 2],
        "dimension": {
            "A": {"label": "Alpha", "category": {"index": {"a1": 0, "a2": 1}, "label": {"a1": "A one", "a2": "A two"}}},
            "B": {"label": "Beta", "category": {"index": ["b1", "b2"], "label": {"b1": "B one", "b2": "B two"}}},
        },
        "value": [1, 2, 3, 4],
    }
    return dataset | overrides


def test_row_major_order() -> None:
    records = to_records(build_dataset())
    assert [(record["Alpha"], record["Beta"], record["value"]) for record in records] == [
        ("A one", "B one", 1),
        ("A one", "B two", 2),
        ("A two", "B one", 3),
        ("A two", "B two", 4),
    ]
    assert "status" not in records[0]


def test_sparse_values_and_status() -> None:
    records = to_records(build_dataset(value={"0": 1, "3": 4}, status={"1": "..."}))
    assert [record["value"] for record in records] == [1, None, None, 4]
    assert [record["status"] for record in records] == [None, "...", None, None]


def test_index_order_is_respected() -> None:
    dataset = build_dataset()
    dataset["dimension"]["A"]["category"]["index"] = {"a2": 0, "a1": 1}
    assert [record["Alpha"] for record in to_records(dataset)][::2] == ["A two", "A one"]
