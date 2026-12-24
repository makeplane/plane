# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Stickies: the caller's personal notes in the workspace."""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.toolkit import (
    Action,
    body,
    build_annotations,
    build_description,
    envelope,
    missing,
    opt,
    page_params,
    rich_text,
)

NAME = "sticky"
TITLE = "Stickies"

ACTIONS = (
    Action(
        "list",
        (),
        ("query", "cursor", "per_page"),
        note="query matches the text of the note",
        read=True,
    ),
    Action("retrieve", ("sticky_id",), read=True),
    Action("create", (), ("name", "description_html", "description", "color", "background_color")),
    Action(
        "update",
        ("sticky_id",),
        ("name", "description_html", "description", "color", "background_color"),
        note="only the fields you pass are changed",
    ),
    Action("delete", ("sticky_id",), destructive=True),
)

FOOTER = (
    "Stickies are personal: only the caller's own are visible, and they belong to the workspace, not a project. "
    "Pass description_html for formatted text, or description for plain text."
)


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Personal sticky notes in the workspace.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def sticky(
        action: Literal["list", "retrieve", "create", "update", "delete"],
        sticky_id: str = "",
        name: str = "",
        description_html: str = "",
        description: str = "",
        color: str = "",
        background_color: str = "",
        query: str = "",
        cursor: str = "",
        per_page: int = 0,
    ) -> dict[str, Any] | str | None:
        client, workspace_slug = get_plane_client_context()

        stickies = f"workspaces/{workspace_slug}/stickies"

        if action == "list":
            return envelope(client.get(stickies, params=page_params(cursor, per_page, query=query)))

        if action == "create":
            return client.post(
                stickies,
                body(
                    name=opt(name),
                    description_html=rich_text(description_html, description),
                    color=opt(color),
                    background_color=opt(background_color),
                ),
            )

        if not sticky_id:
            return missing(action, "sticky_id")

        if action == "retrieve":
            return client.get(f"{stickies}/{sticky_id}")

        if action == "update":
            return client.patch(
                f"{stickies}/{sticky_id}",
                body(
                    name=opt(name),
                    description_html=rich_text(description_html, description),
                    color=opt(color),
                    background_color=opt(background_color),
                ),
            )

        client.delete(f"{stickies}/{sticky_id}")
        return None
