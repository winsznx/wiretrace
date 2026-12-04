"""The same logical value must always hash to the same digest, whatever order its keys were written in."""

from __future__ import annotations

from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from wiretrace_runner.canonical import canonical_json, content_hash

scalars = st.none() | st.booleans() | st.integers() | st.text(max_size=20)
values = st.recursive(
    scalars,
    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=8), inner, max_size=4),
    max_leaves=12,
)


def reverse_keys(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: reverse_keys(value[k]) for k in reversed(list(value))}
    if isinstance(value, list):
        return [reverse_keys(v) for v in value]
    return value


@settings(max_examples=200, deadline=None)
@given(values)
def test_key_order_never_changes_the_digest(value: Any) -> None:
    assert canonical_json(reverse_keys(value)) == canonical_json(value)
    assert content_hash(reverse_keys(value)) == content_hash(value)


def test_list_order_is_significant() -> None:
    assert content_hash(["a", "b"]) != content_hash(["b", "a"])
