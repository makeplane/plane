# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The connected workspace."""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import HttpError, current_workspace, get_plane_client_context
from plane_mcp.toolkit import Action, build_annotations, build_description

NAME = "workspace"
TITLE = "Workspace"

ACTIONS = (
    Action(
        "retrieve",
        note="the workspace this connection is bound to, checked with Plane: its slug and how the connection "
        "authenticated",
        read=True,
    ),
)

FOOTER = ""


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("The connected workspace.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def workspace(action: Literal["retrieve"]) -> dict[str, Any] | str:
        bound = current_workspace()
        # The slug is only what the connection claimed. One small read proves the key's
        # user is a member of that workspace, so "connected" means what it says.
        client, workspace_slug = get_plane_client_context()
        try:
            client.get(f"workspaces/{workspace_slug}/projects-lite", params={"per_page": 1})
        except HttpError as exc:
            if exc.status_code in (401, 403, 404):
                return (
                    f"Error: this connection's API key cannot use workspace {workspace_slug!r} "
                    f"(Plane answered HTTP {exc.status_code}). Check the slug, and that the key's user "
                    "is a member of that workspace."
                )
            raise
        return bound
