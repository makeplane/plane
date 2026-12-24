# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Surface-wide invariants.

Every rule here corresponds to a defect that has actually occurred, or to a
regression this design would otherwise allow. They are cheap, need no network,
and are the reason the surface does not need a code generator to stay uniform.
"""

from __future__ import annotations

import json
from typing import Literal, get_args, get_origin, get_type_hints

import pytest

from plane_mcp.toolkit.spec import action_names

# Ratchets. Lowering these is routine; raising one is a design decision.
LISTING_BUDGET_CHARS = 29_500  # measured 28,256 chars; about 4% headroom
MAX_ADVERTISED_TOOLS = 16  # 15 advertised; the strictest published client cap is 40
NAME_BUDGET = 46  # 64-char provider limit, less room for a client prefix

# Actions starting with any of these must be marked read-only.
READ_PREFIXES = ("list", "retrieve", "get", "search", "count", "read", "me")


def _module_ids(mods):
    return [m.NAME for m in mods]


# The advertised catalogue, in order. Tool definitions sit at the front of a
# client's prompt cache, so changing this order invalidates every live
# conversation. Editing this list is the deliberate act that makes that happen;
# appending to it is not.
CATALOGUE = [
    "cycle",
    "intake",
    "label",
    "member",
    "module",
    "project",
    "state",
    "sticky",
    "workitem",
    "workitem_activity",
    "workitem_attachment",
    "workitem_comment",
    "workitem_link",
    "workitem_relation",
    "workspace",
]


def test_resource_order_is_pinned(resource_modules):
    """The catalogue order is a wire-format guarantee, not an artefact of `sorted()`.

    It used to be whatever `pkgutil` yielded over sorted filenames, so renaming a
    module silently reordered the listing and busted every client's prompt cache
    with a green suite. Pinning it here turns that into a visible diff.
    """
    assert _module_ids(resource_modules) == CATALOGUE


def test_module_filename_matches_its_tool_name(resource_modules):
    """Keeps the catalogue greppable: `workitem` lives in `workitem.py`."""
    for mod in resource_modules:
        filename = mod.__name__.rsplit(".", 1)[-1]
        assert filename == mod.NAME, f"{filename}.py declares NAME = {mod.NAME!r}"


def test_every_module_declares_its_contract(resource_modules):
    for mod in resource_modules:
        assert mod.NAME, f"{mod.__name__} has no NAME"
        assert mod.ACTIONS, f"{mod.NAME} declares no ACTIONS"
        assert hasattr(mod, "register"), f"{mod.NAME} has no register()"


def test_module_names_are_unique(resource_modules):
    names = _module_ids(resource_modules)
    assert len(names) == len(set(names))


def test_action_names_are_unique_within_a_resource(resource_modules):
    for mod in resource_modules:
        names = action_names(mod.ACTIONS)
        assert len(names) == len(set(names)), f"{mod.NAME} repeats an action name"


def test_read_actions_are_marked_read(resource_modules):
    """A read action that forgets `read=True` silently downgrades the annotation."""
    for mod in resource_modules:
        for action in mod.ACTIONS:
            if action.name.startswith(READ_PREFIXES) and not action.read:
                pytest.fail(f"{mod.NAME}.{action.name} looks like a read but is not marked read=True")


def test_delete_actions_are_marked_destructive(resource_modules):
    for mod in resource_modules:
        for action in mod.ACTIONS:
            if action.name.startswith("delete") and not action.destructive:
                pytest.fail(f"{mod.NAME}.{action.name} deletes but is not marked destructive=True")


def test_action_literal_matches_the_declaration(resource_modules, registered):
    """The signature is the schema; the declaration is the docs. They must agree."""
    for mod in resource_modules:
        tool = registered[mod.NAME]
        hints = get_type_hints(tool.fn)
        if "action" not in hints:
            assert len(mod.ACTIONS) == 1, f"{mod.NAME} has multiple actions but no action parameter"
            continue
        literal = hints["action"]
        assert get_origin(literal) is Literal, f"{mod.NAME}.action must be a Literal"
        assert get_args(literal) == action_names(mod.ACTIONS), (
            f"{mod.NAME}: Literal {get_args(literal)} != ACTIONS {action_names(mod.ACTIONS)}"
        )


def test_declared_parameters_exist_in_the_signature(resource_modules, registered):
    """Guards a description that names a parameter which was renamed or removed."""
    for mod in resource_modules:
        properties = registered[mod.NAME].parameters["properties"]
        for action in mod.ACTIONS:
            for param in action.requires + action.optional:
                assert param in properties, f"{mod.NAME}.{action.name} documents unknown parameter {param!r}"


def test_description_is_generated_from_the_declaration(resource_modules, registered):
    """A hand-edited description would drift from ACTIONS; this catches it."""
    for mod in resource_modules:
        description = registered[mod.NAME].description or ""
        for action in mod.ACTIONS:
            assert action.line() in description, (
                f"{mod.NAME}: description is missing the generated line for {action.name!r}"
            )


def test_no_untyped_parameters(listing):
    """An untyped object blocks strict mode and makes the model guess the shape."""
    for tool in listing:
        for name, prop in tool["inputSchema"]["properties"].items():
            branches = [prop, *prop.get("anyOf", [])]
            for branch in branches:
                if branch.get("type") == "object":
                    assert branch.get("additionalProperties") is False, f"{tool['name']}.{name} is an untyped object"


@pytest.mark.parametrize("tool_name", CATALOGUE)
def test_schemas_are_strict_compatible(tool_name, listing):
    tool = next(tool for tool in listing if tool["name"] == tool_name)
    assert tool["inputSchema"].get("additionalProperties") is False, tool_name
    assert tool["inputSchema"].get("required") == ["action"] or "action" not in tool["inputSchema"]["properties"], (
        tool_name
    )


def test_every_tool_has_annotations_and_a_title(listing):
    for tool in listing:
        annotations = tool.get("annotations")
        assert annotations, f"{tool['name']} has no annotations"
        assert annotations.get("title"), f"{tool['name']} has no title"


def test_read_only_hint_matches_the_actions(resource_modules, registered):
    for mod in resource_modules:
        annotations = registered[mod.NAME].annotations
        assert annotations.readOnlyHint == all(a.read for a in mod.ACTIONS), mod.NAME
        assert annotations.destructiveHint == any(a.destructive for a in mod.ACTIONS), mod.NAME


def test_no_output_schemas_are_advertised(listing):
    """Two thirds of the wire payload, for a field no model receives."""
    assert not [tool["name"] for tool in listing if "outputSchema" in tool]


def test_tool_names_leave_room_for_client_prefixes(listing):
    for tool in listing:
        assert len(tool["name"]) <= NAME_BUDGET, tool["name"]


def test_listing_is_deterministic(registered):
    """Tool definitions head a client's prompt cache; reordering invalidates it.

    Pinned to `CATALOGUE` rather than asserted `sorted()`. Alphabetical order was an
    artefact of the `pkgutil` scan this package used to do over sorted filenames; kept
    as an assertion afterwards, it forced every new resource into the middle of the
    listing, shifting every tool below it and costing the cached prefix each time.
    `test_resource_order_is_pinned` checks the same order at the module level, so a
    mismatch between the two means registration dropped or reordered a resource.
    """
    assert list(registered) == CATALOGUE


def test_tool_count_is_within_client_caps(listing):
    assert len(listing) <= MAX_ADVERTISED_TOOLS, (
        f"{len(listing)} tools advertised; the strictest published client cap is 40"
    )


def test_listing_is_within_budget(listing):
    """Ratchet against re-bloat -- the surface growing back one merge at a time."""
    payload = sum(len(json.dumps(tool, separators=(",", ":"))) for tool in listing)
    assert payload <= LISTING_BUDGET_CHARS, f"listing is {payload} chars"


def test_registering_reports_how_many_tools_it_advertises():
    from fastmcp import FastMCP

    from plane_mcp.tools import register_tools
    from plane_mcp.tools.registry import RESOURCES

    assert register_tools(FastMCP("count")) == len(RESOURCES) == len(CATALOGUE)
