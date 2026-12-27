# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The intake (triage) queue for a project.

Intake items wrap an ordinary work item. Every action here takes the *work item*
id -- the `issue` field of an intake record -- not the intake record's own id.
"""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.toolkit import (
    DEFAULT_PER_PAGE,
    Action,
    body,
    build_annotations,
    build_description,
    envelope,
    missing,
    one_of,
    opt,
    page_size,
    per_page_error,
    query,
)

NAME = "intake"
TITLE = "Intake queue"

PRIORITIES = ("urgent", "high", "medium", "low", "none")

ACTIONS = (
    Action("list", ("project_id",), ("cursor", "per_page"), read=True),
    Action("retrieve", ("project_id", "workitem_id"), read=True),
    Action("create", ("project_id", "name"), ("description_html", "priority")),
    Action(
        "update",
        ("project_id", "workitem_id"),
        ("status", "snoozed_till", "duplicate_to", "source", "source_email"),
        note="pass status to make a triage decision",
    ),
    Action(
        "delete",
        ("project_id", "workitem_id"),
        note="also deletes the work item itself, unless the item was accepted",
        destructive=True,
    ),
)

FOOTER = (
    "workitem_id is the `issue` field of an intake record, not the record's own id. "
    "status: -2 pending, -1 declined, 0 snoozed (needs snoozed_till), 1 accepted, "
    "2 duplicate (needs duplicate_to). "
    f"priority is one of: {', '.join(PRIORITIES)}. "
    "status, snoozed_till, duplicate_to, source and source_email take effect only for a project admin; "
    "for the item's creator the update succeeds and leaves them as they were. "
    "list and retrieve leave out an item whose snooze has lapsed."
)


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("The intake (triage) queue for a project.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def intake(
        action: Literal["list", "retrieve", "create", "update", "delete"],
        project_id: str = "",
        workitem_id: str = "",
        name: str = "",
        description_html: str = "",
        priority: str = "",
        # -2 is a real status, so status uses an explicit unset rather than 0.
        status: int | None = None,
        snoozed_till: str = "",
        duplicate_to: str = "",
        source: str = "",
        source_email: str = "",
        cursor: str = "",
        per_page: int = 0,
    ) -> dict[str, Any] | str | None:
        client, workspace_slug = get_plane_client_context()

        if not project_id:
            return missing(action, "project_id")

        intake_issues = f"workspaces/{workspace_slug}/projects/{project_id}/intake-issues"

        if action == "list":
            per_page = page_size(cursor, per_page, DEFAULT_PER_PAGE)
            if error := per_page_error(per_page):
                return error
            return envelope(client.get(intake_issues, params=query(cursor=cursor, per_page=per_page)))

        if action == "create":
            if not name:
                return missing(action, "name")
            if error := one_of("priority", priority, PRIORITIES):
                return error
            # The API requires the work item nested under `issue`; a flat payload is rejected.
            return client.post(
                intake_issues,
                {"issue": body(name=name, description_html=opt(description_html), priority=opt(priority))},
            )

        if not workitem_id:
            return missing(action, "workitem_id")

        if action == "retrieve":
            return client.get(f"{intake_issues}/{workitem_id}")

        if action == "update":
            if status == 0 and not snoozed_till:
                return "Error: snoozed_till is required when status=0 (snoozed)."
            if status == 2 and not duplicate_to:
                return "Error: duplicate_to is required when status=2 (duplicate)."
            if status is None and not (snoozed_till or duplicate_to or source or source_email):
                return missing(action, "status (or a source field to edit)")
            changes = body(
                status=status,
                snoozed_till=opt(snoozed_till),
                duplicate_to=opt(duplicate_to),
                source=opt(source),
                source_email=opt(source_email),
            )
            if status is not None and not snoozed_till:
                # A decision with no date is not a snooze (that one was refused above), so it
                # ends one. Plane keeps the old date otherwise, and hides the item from list
                # and retrieve once it passes.
                changes["snoozed_till"] = None
            # One PATCH route carries triage fields and source metadata alike.
            return client.patch(f"{intake_issues}/{workitem_id}", changes)

        client.delete(f"{intake_issues}/{workitem_id}")
        return None
