# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The surface spells it `workitem`, everywhere a model can read."""

from __future__ import annotations

import json
import re

import pytest

from plane_mcp.toolkit.spec import action_names

RESIDUE = re.compile(r"work_item[a-z_]*")


def _residue(text: str) -> set[str]:
    return set(RESIDUE.findall(text or ""))


def test_no_tool_name_or_action_says_work_item(resource_modules):
    for mod in resource_modules:
        assert not _residue(mod.NAME), mod.NAME
        for action in action_names(mod.ACTIONS):
            assert not _residue(action), f"{mod.NAME}.{action}"


def test_no_advertised_schema_says_work_item(listing):
    """Names, descriptions, parameters and annotations, as the client receives them."""
    found: list[str] = []
    for tool in listing:
        for param, prop in tool["inputSchema"]["properties"].items():
            if hits := _residue(param):
                found.append(f"{tool['name']}.{param}: {hits}")
            if hits := _residue(prop.get("description", "")):
                found.append(f"{tool['name']}.{param} description: {hits}")
        for field in ("name", "description"):
            if hits := _residue(tool.get(field, "")):
                found.append(f"{tool['name']} {field}: {hits}")
        if hits := _residue(json.dumps(tool.get("annotations") or {})):
            found.append(f"{tool['name']} annotations: {hits}")
    assert not found, "the advertised listing still says work_item:\n  " + "\n  ".join(found)


@pytest.mark.parametrize(
    ("tool_name", "args"),
    [
        ("workitem", {"action": "retrieve"}),
        ("workitem", {"action": "list"}),
        ("workitem_relation", {"action": "create", "project_id": "p"}),
        ("workitem_activity", {"action": "retrieve", "project_id": "p"}),
    ],
    ids=["retrieve", "list", "relation-create", "activity-retrieve"],
)
def test_validation_errors_name_the_surface_parameter(tool_name, args, registered, spy):
    """The error is what a model reads to correct itself, so it must name our param.

    These are generated from the values the caller passed, so an internal keyword leaking
    into one would tell the model to send a parameter the schema rejects.
    """
    result = registered[tool_name].fn(**args)
    assert isinstance(result, str) and result.startswith("Error:"), result
    assert not _residue(result), result
