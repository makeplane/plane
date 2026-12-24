# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Every tool or action a description points at must actually exist.

Descriptions are instructions the model follows literally. A reference to a tool
that was renamed away sends it to call something that is not there, and the
failure reads as the model's fault rather than ours.

The convention, enforced here: write a cross-reference in backticks, as
`` `tool action` `` or `` `tool` ``. Plain prose is never parsed as a reference,
so "the workspace palette" stays prose while `` `member list_project` `` is
checked.
"""

from __future__ import annotations

import re

from plane_mcp.toolkit.spec import action_names

BACKTICKED = re.compile(r"`([^`]+)`")
REFERENCE = re.compile(r"^([a-z][a-z0-9_]*)(?:\s+([a-z][a-z0-9_]*))?$")


def _texts(tool):
    """Every string on a tool that a model reads."""
    yield "<description>", tool.description or ""
    for name, prop in tool.parameters["properties"].items():
        if prop.get("description"):
            yield f"param {name}", prop["description"]


def test_backticked_references_resolve(registered, resource_modules):
    """`member list_project` must name a real action on a real tool."""
    tools = set(registered)
    actions = {mod.NAME: set(action_names(mod.ACTIONS)) for mod in resource_modules}

    broken = []
    for name, tool in registered.items():
        for where, text in _texts(tool):
            for span in BACKTICKED.findall(text):
                match = REFERENCE.match(span.strip())
                if not match:
                    continue
                lead, follow = match.group(1), match.group(2)
                if lead not in tools:
                    if follow is not None:
                        broken.append(f"{name} :: {where} -> `{span}`: there is no tool named {lead!r}")
                    continue  # one word: a backticked field name or value, not a reference
                if follow is None or follow in actions[lead]:
                    continue
                broken.append(f"{name} :: {where} -> `{span}`: {lead} has no action {follow!r}")
    assert not broken, "descriptions name tools or actions that do not exist:\n  " + "\n  ".join(broken)


def _resolves(reference: str, registered, actions) -> str | None:
    """None if `tool` or `tool action` names something real, else why not."""
    match = REFERENCE.match(reference.strip().strip("`"))
    if not match:
        return f"{reference!r} is not a `tool action` reference"
    tool, action = match.group(1), match.group(2)
    if tool not in registered:
        return f"`{tool}` is not an advertised tool"
    if action and action not in actions[tool]:
        return f"`{tool} {action}`: {tool} has no action {action!r}"
    return None


def test_the_server_instructions_name_live_tools(registered, resource_modules):
    """The instructions are the first thing a client reads, before any listing.

    They carry a numbered procedure, so a name that is merely *callable* is not
    enough -- a model told to use a tool it cannot see in its own listing has to
    guess.
    """
    from plane_mcp.instructions import SERVER_INSTRUCTIONS

    actions = {mod.NAME: set(action_names(mod.ACTIONS)) for mod in resource_modules}
    broken = [
        f"`{span}` -> {problem}"
        for span in BACKTICKED.findall(SERVER_INSTRUCTIONS)
        if REFERENCE.match(span.strip()) and (problem := _resolves(span, registered, actions))
    ]
    assert not broken, "the server instructions point at tools that do not exist:\n  " + "\n  ".join(broken)


def test_the_server_instructions_carry_references_to_check(registered):
    """Guards the test above against passing because the pattern found nothing."""
    from plane_mcp.instructions import SERVER_INSTRUCTIONS

    references = [span for span in BACKTICKED.findall(SERVER_INSTRUCTIONS) if REFERENCE.match(span.strip())]
    assert {"workitem search", "workitem list", "project list"} <= set(references)
