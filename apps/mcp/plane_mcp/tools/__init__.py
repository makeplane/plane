# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Consolidated tool surface: one action-dispatch tool per Plane resource."""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any

from fastmcp import FastMCP
from fastmcp.tools.tool import ToolResult
from fastmcp.utilities.logging import get_logger

from plane_mcp.toolkit import Refused, StripOutputSchemas

logger = get_logger(__name__)


def refusal_result(message: str) -> ToolResult:
    """A call the server refused, as MCP reports one: the sentence, flagged `isError`.

    The sentence still reaches the model, which is what it corrects itself from.
    The flag is for a client that reads only that to tell whether a call worked.
    """
    return ToolResult(content=message, is_error=True)


class _RefusalsAsErrors:
    """`mcp.tool`, registering each tool so that a refusal it returns is an error result.

    A tool refuses a call by returning the sentence that says what to send
    instead, and returns a string for nothing else: a record is a dict or a
    list, and a file's text is a content block. A helper that cannot return
    raises Refused with the sentence, which is reported the same way.
    """

    def __init__(self, mcp: FastMCP) -> None:
        self._mcp = mcp

    def tool(self, **options: Any) -> Callable[[Callable[..., Any]], Any]:
        register = self._mcp.tool(**options)

        def decorate(fn: Callable[..., Any]) -> Any:
            # wraps() keeps the signature FastMCP derives the input schema from.
            @functools.wraps(fn)
            def call(*args: Any, **kwargs: Any) -> Any:
                try:
                    result = fn(*args, **kwargs)
                except Refused as refusal:
                    return refusal_result(str(refusal))
                return refusal_result(result) if isinstance(result, str) else result

            return register(call)

        return decorate


def register_tools(mcp: FastMCP) -> int:
    """Register every resource tool. Returns the number advertised."""
    # Imported here, not at module scope: `registry` imports the resource modules
    # out of this package, so a top-level import would run while this module is
    # still initialising.
    from plane_mcp.tools.registry import RESOURCES

    registrar = _RefusalsAsErrors(mcp)
    for mod in RESOURCES:
        mod.register(registrar)

    mcp.add_transform(StripOutputSchemas())

    # Several clients cap how many tools they load and drop the rest silently.
    # One number in the log lets an operator compare against their client's limit.
    logger.info("Plane MCP: advertising %d tools", len(RESOURCES))
    return len(RESOURCES)
