# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Labels within a project."""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.toolkit import Action, body, build_annotations, build_description, envelope, missing, opt, page_params

NAME = "label"
TITLE = "Labels"

ACTIONS = (
    Action("list", ("project_id",), ("cursor", "per_page"), read=True),
    Action("retrieve", ("project_id", "label_id"), read=True),
    Action(
        "create",
        ("project_id", "name"),
        ("color", "description", "parent", "external_source", "external_id"),
        note="a new label is placed after the existing ones; reposition it with update sort_order",
    ),
    Action(
        "update",
        ("project_id", "label_id"),
        ("name", "color", "description", "parent", "sort_order", "external_source", "external_id"),
        note="only the fields you pass are changed",
    ),
    Action("delete", ("project_id", "label_id"), destructive=True),
)

FOOTER = "color is a hex code such as #EF4444. parent is the UUID of another label, for nesting."


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Labels within a project.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def label(
        action: Literal["list", "retrieve", "create", "update", "delete"],
        project_id: str = "",
        label_id: str = "",
        name: str = "",
        color: str = "",
        description: str = "",
        parent: str = "",
        # 0 is a real sort position, so it cannot use the 0 sentinel.
        sort_order: float | None = None,
        external_source: str = "",
        external_id: str = "",
        cursor: str = "",
        per_page: int = 0,
    ) -> dict[str, Any] | str | None:
        client, workspace_slug = get_plane_client_context()

        if not project_id:
            return missing(action, "project_id")

        labels = f"workspaces/{workspace_slug}/projects/{project_id}/labels"

        if action == "list":
            return envelope(client.get(labels, params=page_params(cursor, per_page)))

        if action == "create":
            if not name:
                return missing(action, "name")
            return client.post(
                labels,
                body(
                    name=name,
                    color=opt(color),
                    description=opt(description),
                    parent=opt(parent),
                    external_source=opt(external_source),
                    external_id=opt(external_id),
                ),
            )

        if not label_id:
            return missing(action, "label_id")

        if action == "retrieve":
            return client.get(f"{labels}/{label_id}")

        if action == "update":
            return client.patch(
                f"{labels}/{label_id}",
                body(
                    name=opt(name),
                    color=opt(color),
                    description=opt(description),
                    parent=opt(parent),
                    sort_order=sort_order,
                    external_source=opt(external_source),
                    external_id=opt(external_id),
                ),
            )

        client.delete(f"{labels}/{label_id}")
        return None
