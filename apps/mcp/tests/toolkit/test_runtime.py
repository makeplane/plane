# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Call-time parameter coercion."""

from __future__ import annotations

import pytest

from plane_mcp.toolkit.runtime import body, coerce_list, ids_of, page_params, query


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("id-1,id-2", ["id-1", "id-2"]),
        ("id-1, id-2", ["id-1", "id-2"]),
        ("id-1", ["id-1"]),
        ('["id-1","id-2"]', ["id-1", "id-2"]),
        ("", None),
    ],
)
def test_an_id_list_splits_on_commas(raw, expected):
    """A UUID never contains a comma, so there it is a separator."""
    assert coerce_list(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Hello, world", ["Hello, world"]),
        ("plain text", ["plain text"]),
        ('["a","b"]', ["a", "b"]),
        ("", None),
    ],
)
def test_free_text_keeps_its_commas(raw, expected):
    """A property's default_value is typed by a person.

    Splitting it turned the one default "Hello, world" into two values and
    reported success -- the same corruption class as re-deriving a value's type
    from how its string looked.
    """
    assert coerce_list(raw, split=False) == expected


@pytest.mark.parametrize(
    "raw",
    [[""], [" "], [","], ",", " , ", '[""]', '[" , "]', ["id-1", ""], ["id-1", " , "]],
    ids=repr,
)
def test_an_id_list_with_an_entry_that_names_nothing_is_refused(raw):
    """Read as an empty list it would clear the field, and only `[]` asks for that."""
    with pytest.raises(ValueError, match=r"assignees has an entry with no id in it.*\[\] to clear assignees"):
        coerce_list(raw, name="assignees")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [([], []), ("[]", []), (None, None), ("", None), ("  ", None)],
    ids=repr,
)
def test_an_empty_list_clears_and_nothing_at_all_is_left_out(raw, expected):
    assert coerce_list(raw, name="assignees") == expected


def test_an_id_given_twice_is_kept_once_where_it_first_stood():
    assert coerce_list(["a", "a", "b", "b,a,c"]) == ["a", "b", "c"]


def test_free_text_is_not_held_to_the_rules_of_an_id_list():
    assert coerce_list(["", "a", "a"], split=False) == ["", "a", "a"]


# --- request shaping --------------------------------------------------------------


def test_a_body_leaves_out_what_was_not_given():
    assert body(name="Bug", description=None) == {"name": "Bug"}


@pytest.mark.parametrize("value", [False, 0, 0.0, "", []])
def test_a_body_keeps_a_falsy_value_that_was_given(value):
    """Only None means "not supplied": False, 0 and an empty list are things to store."""
    assert body(default=value) == {"default": value}


def test_a_query_drops_unset_values_and_is_none_when_nothing_is_left():
    assert query(cursor="", per_page=0, order_by=None) is None
    assert query(cursor="20:1:0", per_page=0, expand="labels") == {"cursor": "20:1:0", "expand": "labels"}


def test_a_flag_is_sent_only_when_it_is_on():
    """False equals 0, so an off flag is unset like any other; a value that must be sent is spelled as text."""
    assert query(archived=False) is None
    assert page_params(archived=False) is None
    assert query(include_archived="false") == {"include_archived": "false"}
    assert page_params("20:1:0", 25, archived=True) == {"cursor": "20:1:0", "per_page": 25, "archived": True}


def test_ids_are_read_from_bare_ids_and_from_expanded_records():
    assert ids_of(["u1", {"id": "u2", "display_name": "Bo"}]) == ["u1", "u2"]


def test_ids_of_nothing_is_an_empty_list():
    assert ids_of(None) == []
    assert ids_of([{"display_name": "no id"}, ""]) == []
