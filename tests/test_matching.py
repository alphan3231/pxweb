"""Folded match rules for Selections, on synthetic metadata (see GLOSSARY.md)."""

from collections.abc import Iterable

import pytest

from pxweb import QueryError
from pxweb.models import TableMetadata, Variable
from pxweb.query import resolve


def build_metadata(*labels: str, codes: tuple[str, ...] | None = None) -> TableMetadata:
    codes = codes or tuple(str(i) for i in range(len(labels)))
    return TableMetadata(title="t", variables=(Variable(code="KRAJ", text="PLACE", values=codes, value_texts=labels),))


def pick_codes(metadata: TableMetadata, selection: str | int | Iterable[str | int]) -> list[str] | None:
    """Returns the codes ``selection`` picks for the PLACE variable of ``metadata``."""
    (resolved_variable,) = resolve(metadata, {"PLACE": selection})
    return resolved_variable.codes


def test_exact_match_beats_folded_match() -> None:
    metadata = build_metadata("Čas", "Cas")
    assert pick_codes(metadata, "čas") == ["0"]
    assert pick_codes(metadata, "cas") == ["1"]


def test_value_code_beats_another_values_label() -> None:
    assert pick_codes(build_metadata("2", "x", codes=("1", "2")), "2") == ["2"]


def test_folded_collision_is_ambiguous() -> None:
    with pytest.raises(QueryError, match=r"ambiguous.*'Čaš'.*'Cāš'"):
        pick_codes(build_metadata("Čaš", "Cāš"), "cas")


def test_labels_differing_only_by_case_are_ambiguous() -> None:
    with pytest.raises(QueryError, match="ambiguous"):
        pick_codes(build_metadata("Total", "TOTAL"), "total")


def test_glob_with_folded_collision_selects_all() -> None:
    assert pick_codes(build_metadata("Čaš", "Cāš", "Dan"), "cas*") == ["0", "1"]


def test_variables_colliding_when_folded_are_ambiguous() -> None:
    variables = [Variable(code=code, text=code, values=("1",), value_texts=("1",)) for code in ("ŠOLA", "SOLA")]
    metadata = TableMetadata(title="t", variables=tuple(variables))
    assert resolve(metadata, {"šola": "1"})[0].codes == ["1"]  # exact match wins
    with pytest.raises(QueryError, match=r"'sóla' is ambiguous.*'ŠOLA', 'SOLA'"):
        resolve(metadata, {"sóla": "1"})


@pytest.mark.parametrize("selection", ["top:0", "top:-1"])
def test_top_below_one_is_rejected(selection: str) -> None:
    with pytest.raises(QueryError, match="Bad top selection"):
        pick_codes(build_metadata("a", "b"), selection)


def test_label_with_glob_characters_is_selected_by_exact_label() -> None:
    metadata = build_metadata("Temperature [°C]", "Rain [mm]")
    assert pick_codes(metadata, "Rain [mm]") == ["1"]


def test_exact_label_that_is_also_a_glob_selects_only_that_value() -> None:
    metadata = build_metadata("[ab]", "a", "b")
    assert pick_codes(metadata, "[ab]") == ["0"]
