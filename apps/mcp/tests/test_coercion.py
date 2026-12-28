# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Schema-driven repair of arguments a client encoded as strings.

Two halves: the rules, exercised directly against hand-written schemas, and the
middleware, exercised through a real server so the ordering against Pydantic
validation is the thing under test rather than an assumption.
"""

from __future__ import annotations

import pytest

from plane_mcp.coercion import accepted_types, coerce_arguments

ARRAY_OF_STRING = {"anyOf": [{"items": {"type": "string"}, "type": "array"}, {"type": "null"}]}
ARRAY_OF_INT = {"items": {"type": "integer"}, "type": "array"}
OBJECT = {"type": "object", "properties": {"name": {"type": "string"}}}
STRING = {"type": "string"}
INTEGER = {"type": "integer"}
NUMBER = {"type": "number"}
BOOLEAN = {"anyOf": [{"type": "boolean"}, {"type": "null"}]}
POLYMORPHIC = {"anyOf": [{"type": "string"}, {"type": "boolean"}, {"type": "integer"}, {"items": {}, "type": "array"}]}


def repair(value, schema):
    """The repaired value for a single parameter."""
    arguments, _ = coerce_arguments({"p": value}, {"properties": {"p": schema}})
    return arguments["p"]


def changed(value, schema) -> bool:
    _, touched = coerce_arguments({"p": value}, {"properties": {"p": schema}})
    return touched == ["p"]


# --- the rules ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "schema", "expected"),
    [
        # The encoding clients actually get wrong.
        ('["a", "b"]', ARRAY_OF_STRING, ["a", "b"]),
        ('["a"]', ARRAY_OF_STRING, ["a"]),
        ("[]", ARRAY_OF_STRING, []),
        ("[1, 2]", ARRAY_OF_INT, [1, 2]),
        ('{"name": "x"}', OBJECT, {"name": "x"}),
        # Scalars.
        ("5", INTEGER, 5),
        ("1.5", NUMBER, 1.5),
        ("5.0", INTEGER, 5),
        ("true", BOOLEAN, True),
        ("False", BOOLEAN, False),
        ("null", BOOLEAN, None),
        ("", BOOLEAN, None),
        # A lone id where a list of ids is wanted.
        ("a", ARRAY_OF_STRING, ["a"]),
    ],
)
def test_a_stringified_value_is_decoded(value, schema, expected):
    assert repair(value, schema) == expected
    assert changed(value, schema)


@pytest.mark.parametrize(
    ("value", "schema"),
    [
        # Already the right type.
        (["a"], ARRAY_OF_STRING),
        (5, INTEGER),
        (True, BOOLEAN),
        (None, ARRAY_OF_STRING),
        # The schema wants a string, so a string is not a mistake.
        ("5", STRING),
        ("true", STRING),
        ('["a"]', STRING),
        # A schema accepting both leaves the caller's choice alone.
        ('["a"]', POLYMORPHIC),
        ("007", POLYMORPHIC),
        # Not the declared type, so the real validation error must survive.
        ("abc", INTEGER),
        ("1.5", INTEGER),
        ("maybe", BOOLEAN),
        ("abc", ARRAY_OF_INT),
        # Malformed JSON is never wrapped into a one-element list.
        ('["a"', ARRAY_OF_STRING),
        ('{"name"', OBJECT),
        # An unknown schema shape is left untouched.
        ("5", {"$ref": "#/$defs/Thing"}),
        ("5", {}),
    ],
)
def test_anything_else_is_passed_through(value, schema):
    assert repair(value, schema) == value
    assert not changed(value, schema)


def test_a_nested_value_is_reached():
    """Repair recurses, so a stringified entry inside a container is decoded too."""
    schema = {"items": {"type": "integer"}, "type": "array"}
    assert repair(["1", "2"], schema) == [1, 2]

    nested = {"type": "object", "properties": {"count": {"type": "integer"}}}
    assert repair({"count": "3"}, nested) == {"count": 3}


def test_an_undeclared_argument_is_left_alone():
    """Validation owns rejecting it; guessing a type for it would be inventing one."""
    arguments, touched = coerce_arguments({"nope": "5"}, {"properties": {}})
    assert arguments == {"nope": "5"}
    assert not touched


def test_only_repaired_parameters_are_reported():
    schema = {"properties": {"a": ARRAY_OF_STRING, "b": STRING, "c": INTEGER}}
    arguments, touched = coerce_arguments({"a": '["x"]', "b": "plain", "c": 7}, schema)
    assert arguments == {"a": ["x"], "b": "plain", "c": 7}
    assert touched == ["a"]


def test_accepted_types_flattens_unions():
    assert accepted_types(ARRAY_OF_STRING) == {"array", "null"}
    assert accepted_types({"type": ["string", "null"]}) == {"string", "null"}
    assert accepted_types({"$ref": "#/$defs/X"}) == frozenset()
    assert accepted_types(None) == frozenset()


def test_booleans_are_not_treated_as_numbers():
    """`json.loads("true")` is a bool; an integer parameter must not accept it."""
    assert repair("true", INTEGER) == "true"


def test_a_numeric_string_is_a_number_not_a_boolean():
    """`"1"` on a `boolean | integer` parameter is 1; only a boolean-only schema reads it as true."""
    assert repair("1", {"anyOf": [{"type": "boolean"}, {"type": "integer"}]}) == 1
    assert repair("1", {"type": "boolean"}) is True


def test_non_dict_arguments_are_returned_unchanged():
    for value in (None, [], "", 0):
        assert coerce_arguments(value, {"properties": {}}) == (value, [])
