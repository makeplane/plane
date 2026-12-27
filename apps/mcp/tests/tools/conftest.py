# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Fixtures for the consolidated surface. No network, no credentials."""

from __future__ import annotations

import asyncio
import inspect
import os

import pytest
from fastmcp import FastMCP

os.environ.setdefault("PLANE_BASE_URL", "http://plane.invalid")
os.environ.setdefault("PLANE_API_KEY", "test")
os.environ.setdefault("PLANE_WORKSPACE_SLUG", "test")

from plane_mcp.tools import register_tools  # noqa: E402
from plane_mcp.tools.registry import RESOURCES  # noqa: E402

from ._fakeapi import FakeAPI  # noqa: E402


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="session")
def resource_modules():
    return RESOURCES


@pytest.fixture(scope="session")
def registered():
    """Every tool as registered, keyed by name."""
    mcp = FastMCP("conformance")
    register_tools(mcp)
    tools = {tool.name: tool for tool in _run(mcp.list_tools())}
    # `fn` is the tool's own function, so a refusal is the sentence it returned.
    # Registered, it is wrapped to flag that sentence as an error result, which
    # tests/test_tool_error_propagation.py checks through a client.
    for tool in tools.values():
        tool.fn = inspect.unwrap(tool.fn)
    return tools


@pytest.fixture(scope="session")
def listing(registered):
    """The advertised listing, as a client receives it."""
    return [tool.to_mcp_tool().model_dump(exclude_none=True) for tool in registered.values()]


@pytest.fixture
def spy(monkeypatch):
    """Swap the Plane client for a recording stand-in, across every resource module.

    Every resource module imports `get_plane_client_context` by value, so each
    module's own reference is patched rather than the definition site.
    """
    client = FakeAPI()
    for mod in RESOURCES:
        if hasattr(mod, "get_plane_client_context"):
            monkeypatch.setattr(mod, "get_plane_client_context", lambda: (client, "acme"))
    return client
