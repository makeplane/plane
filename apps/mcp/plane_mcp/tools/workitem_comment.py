# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Comments on a work item, including the people they mention."""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.toolkit import (
    MENTION_TOKEN,
    Action,
    body,
    build_annotations,
    build_description,
    missing,
    needs,
    opt,
    page_params,
    project_mention_error,
    render_mentions,
    tokenize_mentions,
)

NAME = "workitem_comment"
TITLE = "Work item comments"

ACTIONS = (
    Action("list", ("project_id", "workitem_id"), ("cursor", "per_page"), read=True),
    Action("retrieve", ("project_id", "workitem_id", "comment_id"), read=True),
    Action(
        "create",
        ("project_id", "workitem_id", "comment_html"),
        ("access", "external_source", "external_id"),
    ),
    Action(
        "update",
        ("project_id", "workitem_id", "comment_id"),
        ("comment_html", "access", "external_source", "external_id"),
    ),
    Action("delete", ("project_id", "workitem_id", "comment_id"), destructive=True),
)

FOOTER = (
    "comment_html is HTML, e.g. '<p>Looks good.</p>'. access is INTERNAL or EXTERNAL.\n"
    f"To mention someone, write {MENTION_TOKEN} inline -- '<p>{MENTION_TOKEN} can you review?</p>' -- "
    "and the chip and the notification are generated for you. A bare @name is ordinary text "
    "that notifies nobody. The id must belong to a member of the work item's project; "
    "`member list_project` resolves a name to one. Mentions read back in the same form."
)


def _legible(comment: Any) -> Any:
    """A stored comment with its mention tags rewritten to `@[uuid]` tokens."""
    if html := comment.get("comment_html"):
        comment["comment_html"] = tokenize_mentions(html)
    return comment


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Comments on a work item.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def workitem_comment(
        action: Literal["list", "retrieve", "create", "update", "delete"],
        project_id: str = "",
        workitem_id: str = "",
        comment_id: str = "",
        comment_html: str = "",
        access: str = "",
        external_source: str = "",
        external_id: str = "",
        cursor: str = "",
        per_page: int = 0,
    ) -> dict[str, Any] | str | None:
        client, workspace_slug = get_plane_client_context()

        if error := needs(action, project_id=project_id, workitem_id=workitem_id):
            return error

        comments = f"workspaces/{workspace_slug}/projects/{project_id}/work-items/{workitem_id}/comments"

        if action == "list":
            page = client.get(comments, params=page_params(cursor, per_page))
            for comment in page.get("results") or []:
                _legible(comment)
            return page

        if action == "create":
            if not comment_html:
                return missing(action, "comment_html")
            if error := project_mention_error(client, workspace_slug, project_id, comment_html):
                return error
            return _legible(
                client.post(
                    comments,
                    body(
                        comment_html=render_mentions(comment_html),
                        access=opt(access),
                        external_source=opt(external_source),
                        external_id=opt(external_id),
                    ),
                )
            )

        if not comment_id:
            return missing(action, "comment_id")

        if action == "retrieve":
            return _legible(client.get(f"{comments}/{comment_id}"))

        if action == "update":
            if error := project_mention_error(client, workspace_slug, project_id, comment_html):
                return error
            return _legible(
                client.patch(
                    f"{comments}/{comment_id}",
                    body(
                        comment_html=opt(render_mentions(comment_html)),
                        access=opt(access),
                        external_source=opt(external_source),
                        external_id=opt(external_id),
                    ),
                )
            )

        client.delete(f"{comments}/{comment_id}")
        return None
