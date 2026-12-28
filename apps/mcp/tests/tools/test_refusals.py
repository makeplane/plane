# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""How a refused call reaches the caller: its sentence, flagged as an MCP error result.

A tool refuses by returning the sentence. Registration turns that into an error
result, so a client that reads only the flag does not take a refusal for success.
"""

from __future__ import annotations

import asyncio
from typing import Any, Literal

import pytest
from fastmcp import Client, FastMCP
from mcp.types import TextContent

from plane_mcp.toolkit import Refused, coerce_list
from plane_mcp.tools import _RefusalsAsErrors

REFUSAL = "Error: action 'refuse' requires: project_id."
FILE_TEXT = "Error: disk full\nthe first line of a log somebody attached"


def _register(registrar: Any) -> None:
    @registrar.tool(name="thing", description="A thing.")
    def thing(
        action: Literal["refuse", "refuse_from_a_helper", "record", "nothing", "file"],
        project_id: str = "",
        ids: list[str] | None = None,
    ) -> dict[str, Any] | TextContent | str | None:
        if action == "refuse":
            return REFUSAL
        if action == "record":
            return {"id": project_id, "ids": coerce_list(ids, name="ids")}
        if action == "refuse_from_a_helper":
            raise Refused(REFUSAL)
        if action == "file":
            return TextContent(type="text", text=FILE_TEXT)
        return None


@pytest.fixture(scope="module")
def servers():
    plain, refusing = FastMCP("plain"), FastMCP("refusing")
    _register(plain)
    _register(_RefusalsAsErrors(refusing))
    return plain, refusing


def _call(server: FastMCP, arguments: dict):
    async def run():
        async with Client(server) as client:
            return await client.call_tool_mcp("thing", arguments)

    return asyncio.run(run())


def test_a_refusal_is_an_error_result_that_still_carries_its_sentence(servers):
    _, refusing = servers

    result = _call(refusing, {"action": "refuse"})

    assert result.isError is True
    assert [block.text for block in result.content] == [REFUSAL]


def test_a_refusal_raised_by_a_helper_reaches_the_caller_the_same_way(servers):
    _, refusing = servers

    raised = _call(refusing, {"action": "refuse_from_a_helper"})
    blank = _call(refusing, {"action": "record", "ids": [""]})

    assert (raised.isError, [block.text for block in raised.content]) == (True, [REFUSAL])
    assert blank.isError is True
    assert [block.text for block in blank.content] == [
        "Error: ids has an entry with no id in it. Send the ids, or [] to clear ids."
    ]


def test_without_the_registrar_the_same_refusal_reads_as_a_success(servers):
    """What the registrar is for: this is the result a client would otherwise get."""
    plain, _ = servers

    assert _call(plain, {"action": "refuse"}).isError is False


@pytest.mark.parametrize("action", ["record", "nothing"])
def test_an_answer_is_not_an_error(servers, action):
    _, refusing = servers

    assert _call(refusing, {"action": action, "project_id": "p"}).isError is False


def test_a_files_text_is_not_taken_for_a_refusal_whatever_it_says(servers):
    _, refusing = servers

    result = _call(refusing, {"action": "file"})

    assert result.isError is False
    assert [block.text for block in result.content] == [FILE_TEXT]


def test_the_tool_is_advertised_exactly_as_it_would_be_without_the_registrar(servers):
    """The wrapper must not change the name, description or input schema a client sees."""

    def listing(server: FastMCP) -> list[dict]:
        return [tool.to_mcp_tool().model_dump(exclude_none=True) for tool in asyncio.run(server.list_tools())]

    plain, refusing = servers
    assert listing(refusing) == listing(plain)
