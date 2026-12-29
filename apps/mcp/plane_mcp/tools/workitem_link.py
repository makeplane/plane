# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""External links attached to a work item."""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.toolkit import (
    Action,
    body,
    build_annotations,
    build_description,
    missing,
    needs,
    opt,
    page_params,
)

NAME = "workitem_link"
TITLE = "Work item links"

ACTIONS = (
    Action("list", ("project_id", "workitem_id"), ("cursor", "per_page"), read=True),
    Action("retrieve", ("project_id", "workitem_id", "link_id"), read=True),
    Action("create", ("project_id", "workitem_id", "url"), ("title",)),
    Action(
        "update",
        ("project_id", "workitem_id", "link_id"),
        ("url", "title"),
        note="pass at least one of url or title; only the fields you pass are changed",
    ),
    Action("delete", ("project_id", "workitem_id", "link_id"), destructive=True),
)

FOOTER = (
    "url must be http:// or https://. title is the text Plane shows in place of the URL, "
    "e.g. title='Design spec' for a long Figma link; without one the URL itself is shown."
)


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("External links attached to a work item.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def workitem_link(
        action: Literal["list", "retrieve", "create", "update", "delete"],
        project_id: str = "",
        workitem_id: str = "",
        link_id: str = "",
        url: str = "",
        title: str = "",
        cursor: str = "",
        per_page: int = 0,
    ) -> dict[str, Any] | str | None:
        client, workspace_slug = get_plane_client_context()

        if error := needs(action, project_id=project_id, workitem_id=workitem_id):
            return error

        links = f"workspaces/{workspace_slug}/projects/{project_id}/work-items/{workitem_id}/links"

        if action == "list":
            return client.get(links, params=page_params(cursor, per_page))

        if action == "create":
            if not url:
                return missing(action, "url")
            return client.post(links, body(url=url, title=opt(title)))

        if not link_id:
            return missing(action, "link_id")

        if action == "retrieve":
            return client.get(f"{links}/{link_id}")

        if action == "update":
            if not url and not title:
                return missing(action, "url or title")
            return client.patch(f"{links}/{link_id}", body(url=opt(url), title=opt(title)))

        client.delete(f"{links}/{link_id}")
        return None
