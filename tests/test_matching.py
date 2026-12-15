"""Folded match rules for Selections, on synthetic metadata (see GLOSSARY.md)."""

from collections.abc import Iterable

import pytest

from pxweb import QueryError
from pxweb.models import TableMetadata, Variable
from pxweb.query import resolve


def meta(*labels: str, codes: tuple[str, ...] | None = None) -> TableMetadata:
    codes = codes or tuple(str(i) for i in range(len(labels)))
    return TableMetadata(title="t", variables=(Variable(code="KRAJ", text="PLACE", values=codes, value_texts=labels),))


def picked(m: TableMetadata, sel: str | int | Iterable[str | int]) -> list[str] | None:
    """Returns the codes ``sel`` picks for the PLACE variable of ``m``."""
    (r,) = resolve(m, {"PLACE": sel})
    return r.codes


def test_exact_match_beats_folded_match() -> None:
    m = meta("Čas", "Cas")
    assert picked(m, "čas") == ["0"]
    assert picked(m, "cas") == ["1"]


def test_value_code_beats_another_values_label() -> None:
    assert picked(meta("2", "x", codes=("1", "2")), "2") == ["2"]


def test_folded_collision_is_ambiguous() -> None:
    with pytest.raises(QueryError, match=r"ambiguous.*'Čaš'.*'Cāš'"):
        picked(meta("Čaš", "Cāš"), "cas")


def test_labels_differing_only_by_case_are_ambiguous() -> None:
    with pytest.raises(QueryError, match="ambiguous"):
        picked(meta("Total", "TOTAL"), "total")


def test_glob_with_folded_collision_selects_all() -> None:
    assert picked(meta("Čaš", "Cāš", "Dan"), "cas*") == ["0", "1"]


def test_variables_colliding_when_folded_are_ambiguous() -> None:
    v = [Variable(code=c, text=c, values=("1",), value_texts=("1",)) for c in ("ŠOLA", "SOLA")]
    m = TableMetadata(title="t", variables=tuple(v))
    assert resolve(m, {"šola": "1"})[0].codes == ["1"]  # exact match wins
    with pytest.raises(QueryError, match=r"'sóla' is ambiguous.*'ŠOLA', 'SOLA'"):
        resolve(m, {"sóla": "1"})


@pytest.mark.parametrize("sel", ["top:0", "top:-1"])
def test_top_below_one_is_rejected(sel: str) -> None:
    with pytest.raises(QueryError, match="Bad top selection"):
        picked(meta("a", "b"), sel)


def test_label_with_glob_characters_is_selected_by_exact_label() -> None:
    m = meta("Temperature [°C]", "Rain [mm]")
    assert picked(m, "Rain [mm]") == ["1"]


def test_exact_label_that_is_also_a_glob_selects_only_that_value() -> None:
    m = meta("[ab]", "a", "b")
    assert picked(m, "[ab]") == ["0"]
