# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Workspace and project members."""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.toolkit import (
    Action,
    build_annotations,
    build_description,
    envelope,
    missing,
    needs,
    one_of,
    page_size,
    query,
)

NAME = "member"
TITLE = "Members"

DEFAULT_PER_PAGE = 100

# A project role is a number on the wire; the tool takes its name.
PROJECT_ROLES = {"admin": 20, "member": 15, "guest": 5}

ACTIONS = (
    Action("me", note="the authenticated user", read=True),
    Action("list_workspace", optional=("cursor", "per_page"), read=True),
    Action(
        "list_project",
        ("project_id",),
        ("cursor", "per_page"),
        note="results carry role, is_active and is_bot",
        read=True,
    ),
    Action("add_to_project", ("project_id", "user_id", "role"), note="the person must already be in the workspace"),
)

FOOTER = (
    f"role is one of: {', '.join(PROJECT_ROLES)}. user_id is a person's id from list_workspace. "
    "There is no action to change a member's role or remove a member from a project."
)


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Workspace and project members.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def member(
        action: Literal["me", "list_workspace", "list_project", "add_to_project"],
        project_id: str = "",
        user_id: str = "",
        role: str = "",
        cursor: str = "",
        per_page: int = 0,
    ) -> Any:
        client, workspace_slug = get_plane_client_context()

        if action == "me":
            return client.get("users/me")

        if action == "list_workspace":
            # Only cursor and per_page are honoured on this route.
            return envelope(
                client.get(
                    f"workspaces/{workspace_slug}/members-lite",
                    params=query(cursor=cursor, per_page=page_size(cursor, per_page, DEFAULT_PER_PAGE)),
                )
            )

        if not project_id:
            return missing(action, "project_id")

        if action == "list_project":
            return envelope(
                client.get(
                    f"workspaces/{workspace_slug}/projects/{project_id}/project-members-lite",
                    params=query(cursor=cursor, per_page=page_size(cursor, per_page, DEFAULT_PER_PAGE)),
                )
            )

        if error := needs(action, user_id=user_id, role=role):
            return error
        if error := one_of("role", role, tuple(PROJECT_ROLES)):
            return error
        return client.post(
            f"workspaces/{workspace_slug}/projects/{project_id}/members",
            {"member": user_id, "role": PROJECT_ROLES[role]},
        )
