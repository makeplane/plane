# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The README must match the catalogue and the configuration it documents.

A contributor adding a tool has no reason to remember the README, so its table
rots silently and the first person to notice is a user following it. It is
checked against the live surface here instead.
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest
from fastmcp import FastMCP

ROOT = Path(__file__).resolve().parent.parent
BACKTICKED = re.compile(r"`([a-z_]+)`")


@pytest.fixture(scope="module")
def surface():
    """The catalogue and its registered tool names."""
    from plane_mcp.tools import register_tools
    from plane_mcp.tools.registry import RESOURCES

    mcp = FastMCP("docs")
    register_tools(mcp)
    tools = asyncio.new_event_loop().run_until_complete(mcp.list_tools())
    return RESOURCES, {tool.name for tool in tools}


def test_the_readme_lists_every_tool_and_action(surface):
    from plane_mcp.toolkit.spec import action_names

    resources, registered = surface
    text = (ROOT / "README.md").read_text()
    # Cells may be padded: a markdown formatter aligns table columns.
    rows = {name: actions for name, actions in re.findall(r"^\|\s*`([a-z_]+)`\s*\|[^|]*\|\s*(.+?)\s*\|$", text, re.M)}

    assert not sorted(registered - set(rows)), "a tool is missing from the README table"
    assert not sorted(set(rows) - registered), "the README table names a tool that does not exist"

    for mod in resources:
        actual = set(action_names(mod.ACTIONS))
        documented = set(BACKTICKED.findall(rows[mod.NAME]))
        assert documented == actual, f"{mod.NAME}: README lists {sorted(documented)}, ACTIONS has {sorted(actual)}"


def test_the_readme_states_the_real_tool_count(surface):
    from plane_mcp.toolkit.spec import action_names

    resources, registered = surface
    text = (ROOT / "README.md").read_text()
    actions = sum(len(action_names(mod.ACTIONS)) for mod in resources)
    assert f"**{len(registered)} tools**" in text, f"the README does not say {len(registered)} tools"
    assert f"{actions} operations" in text, f"the README does not say {actions} operations"


def test_the_documented_env_vars_exist():
    """Every variable the README promises is one the code reads."""
    readme = (ROOT / "README.md").read_text()
    documented = set(re.findall(r"`((?:PLANE|MCP|LOG)_[A-Z_]+|HTTPS?_PROXY)`", readme))
    source = "\n".join(path.read_text() for path in (ROOT / "plane_mcp").rglob("*.py"))
    # MCP_REPLICAS belongs to docker-compose.yml, which starts or leaves out the service.
    unread = sorted(name for name in documented - {"MCP_REPLICAS"} if name not in source)
    assert not unread, f"the README documents variables the code never reads: {unread}"


def test_the_readme_names_the_endpoint_the_server_serves():
    """The path in the setup instructions is the one the HTTP app mounts."""
    from plane_mcp.__main__ import api_key_path

    assert f"{api_key_path('/mcp')}/mcp" in (ROOT / "README.md").read_text()
