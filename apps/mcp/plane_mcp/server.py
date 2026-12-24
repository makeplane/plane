# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""FastMCP server factories for the two supported transports."""

from __future__ import annotations

import os

from fastmcp import FastMCP
from mcp.types import Icon

from plane_mcp.auth import PlaneHeaderAuthProvider
from plane_mcp.instructions import SERVER_INSTRUCTIONS
from plane_mcp.middleware import (
    CoerceArguments,
    PlaneLoggingMiddleware,
    ReportUnreachablePlane,
    ValidateActionArguments,
)
from plane_mcp.tools import register_tools

# Payloads carry work item titles, descriptions and comments. Off unless an
# operator asks for them.
LOG_PAYLOADS = os.getenv("LOG_PAYLOADS", "false").lower() == "true"

ICONS = [Icon(src="https://plane.so/favicon.ico", alt="Plane MCP Server")]


def _configured(mcp: FastMCP) -> FastMCP:
    """The middleware stack and tools every transport shares."""
    mcp.add_middleware(PlaneLoggingMiddleware(include_payloads=LOG_PAYLOADS))
    mcp.add_middleware(ReportUnreachablePlane())
    mcp.add_middleware(CoerceArguments())
    mcp.add_middleware(ValidateActionArguments())
    register_tools(mcp)
    return mcp


def get_header_mcp() -> FastMCP:
    """Streamable HTTP: each request carries its own API key and workspace slug."""
    header_mcp = FastMCP(
        "Plane MCP Server",
        instructions=SERVER_INSTRUCTIONS,
        icons=ICONS,
        website_url="https://plane.so",
        auth=PlaneHeaderAuthProvider(
            required_scopes=["read", "write"],
        ),
    )
    return _configured(header_mcp)


def get_stdio_mcp() -> FastMCP:
    """stdio: the API key and workspace slug come from the environment."""
    stdio_mcp = FastMCP(
        "Plane MCP Server (stdio)",
        instructions=SERVER_INSTRUCTIONS,
        icons=ICONS,
        website_url="https://plane.so",
    )
    return _configured(stdio_mcp)
