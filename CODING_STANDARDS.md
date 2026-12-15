# Coding standards

- **Docstrings are reST:** parameters, returns and raises use field lists (`:param name:`, `:returns:`, `:raises Type:`), not Google or NumPy sections.
- **A data class's docstring describes the class:** it opens with what the class is and lists its fields, such as "One results page, as read by a page reader: its Items, reported count and blocked flag." An opener like "What a page reader makes of one page" is a finding.
- **Type hints say what the code does:** a reader should learn from the signature what the function is for.
  - **Parameters** take the most general type the body actually relies on, so any caller whose argument behaves that way can pass it (the Liskov substitution principle): `Sequence[Item]` if the body only indexes and iterates, `Iterable[Item]` if it only loops, `Mapping[str, Item]` if it only reads. Use `list[Item]` or `dict[str, Item]` only when the body mutates the argument or needs a list's own methods.
  - **Returns** are concrete: `list[Item]`, not `Sequence[Item]` or `Iterable[Item]`, unless the function is a generator.
  - **Never a hint that tells the reader nothing** when a real type is known: no bare `list` or `dict` (give the element types), no `Any` or `object` for a value with a known shape. Use a `TypedDict` or dataclass for a record, a `Literal` or enum for a fixed set of values, a `Protocol` for "anything with these methods", and a named type or `NewType` where a bare `str` or `int` would hide its meaning.
  - `Any` is a last resort for data whose shape is truly unknown, such as parsed JSON before it is validated, with a comment saying why.

  A hint that hides what the code does, or asks for more than the body uses, is a finding.
- **Every function is fully annotated:** every function in every Python file (source, tests, fixtures, `conftest.py`, scripts, helpers) has type hints on every parameter and its return, enforced by `mypy .` with `disallow_untyped_defs` and `disallow_incomplete_defs`. A test function returns `-> None`; a fixture's parameters and return carry real types.
- **A docstring opens with the result:** its first line says what the function returns (or does) in plain words, such as "Returns the time as "14:05", or "Tue 9 Dec 14:05" for another day." A line that only gestures at the shape (`repo -> app`, `HH:MM today, else ...`) or names an implementation detail instead of the result is a finding. Say what `None` or an empty value means when the function can return one.
- **Clear function names:** a function is named for what it does or returns, in full words, private functions (`_name`) too: `format_time_of_day`, not `clock`; `build_run_entry`, not `_run`. A short or cryptic name (`when`, `_kind_of`) that the reader must look up is a finding.
- **Private functions, not inline ones:** a helper is a module-level `_name` function that takes what it needs as arguments, not a function defined inside another function. A nested `def` holding more than a line or two is a finding.
- **Functions that do real work have a docstring:** private ones too. A function with several steps, a loop, a retry or process handling, and no docstring, is a finding.
