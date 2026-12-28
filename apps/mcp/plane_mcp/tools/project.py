# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Projects in a workspace."""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.timezones import TIMEZONES
from plane_mcp.toolkit import (
    Action,
    body,
    build_annotations,
    build_description,
    csv,
    missing,
    needs,
    opt,
    page_size,
    query,
)

NAME = "project"
TITLE = "Projects"

DEFAULT_PER_PAGE = 100

SUMMARY_FIELDS = ("members", "states", "labels", "cycles", "modules", "issues", "intakes", "pages")

ACTIONS = (
    Action(
        "list",
        (),
        ("include_archived", "cursor", "per_page", "order_by"),
        note="trimmed fields, use retrieve for full detail; archived projects are left out unless include_archived",
        read=True,
    ),
    Action("retrieve", ("project_id",), read=True),
    Action(
        "create",
        ("name", "identifier"),
        (
            "description",
            "project_lead",
            "default_assignee",
            "emoji",
            "cover_image",
            "timezone",
            "archive_in",
            "close_in",
            "modules",
            "cycles",
            "views",
            "pages",
            "intakes",
            "external_source",
            "external_id",
        ),
    ),
    Action(
        "update",
        ("project_id",),
        (
            "name",
            "description",
            "identifier",
            "project_lead",
            "default_assignee",
            "emoji",
            "cover_image",
            "timezone",
            "archive_in",
            "close_in",
            "default_state",
            "modules",
            "cycles",
            "views",
            "pages",
            "intakes",
            "external_source",
            "external_id",
        ),
        note="only the fields you pass are changed",
    ),
    Action("delete", ("project_id",), destructive=True),
    Action("archive", ("project_id",)),
    Action("unarchive", ("project_id",)),
    Action("summary", ("project_id",), ("fields",), note="counts of what the project holds", read=True),
)

FOOTER = (
    "identifier is the short work item prefix, such as ENG. "
    "project_lead and default_assignee are member ids -- get them from `member list_workspace`. "
    "modules, cycles, views, pages and intakes switch that feature on or off for the project; "
    "omitted ones are left as they are. "
    "archive_in and close_in are months, 0 to 12; 0 switches that automation off. "
    f"summary fields is a comma-separated subset of: {', '.join(SUMMARY_FIELDS)}; omit it for every count."
)


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Projects in a workspace.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def project(
        action: Literal["list", "retrieve", "create", "update", "delete", "archive", "unarchive", "summary"],
        project_id: str = "",
        name: str = "",
        identifier: str = "",
        description: str = "",
        project_lead: str = "",
        default_assignee: str = "",
        emoji: str = "",
        cover_image: str = "",
        timezone: str = "",
        # 0 switches the automation off, so these cannot use the 0 sentinel.
        archive_in: int | None = None,
        close_in: int | None = None,
        default_state: str = "",
        external_source: str = "",
        external_id: str = "",
        # Feature toggles are tri-state: False disables, unset leaves alone.
        modules: bool | None = None,
        cycles: bool | None = None,
        views: bool | None = None,
        pages: bool | None = None,
        intakes: bool | None = None,
        fields: str = "",
        include_archived: bool = False,
        cursor: str = "",
        per_page: int = 0,
        order_by: str = "",
    ) -> dict[str, Any] | str | None:
        client, workspace_slug = get_plane_client_context()

        if timezone and timezone not in TIMEZONES:
            return f"Error: {timezone!r} is not a recognised timezone."
        zone: str | None = timezone or None

        projects = f"workspaces/{workspace_slug}/projects"

        if action == "list":
            return client.get(
                f"workspaces/{workspace_slug}/projects-lite",
                params=query(
                    cursor=cursor,
                    per_page=page_size(cursor, per_page, DEFAULT_PER_PAGE),
                    order_by=order_by,
                    # Sent lowercase, and False is sent: the API reads "true" / "false".
                    include_archived=str(include_archived).lower(),
                ),
            )

        if action == "create":
            if error := needs(action, name=name, identifier=identifier):
                return error
            return client.post(
                projects,
                body(
                    name=name,
                    identifier=identifier,
                    description=opt(description),
                    project_lead=opt(project_lead),
                    default_assignee=opt(default_assignee),
                    emoji=opt(emoji),
                    cover_image=opt(cover_image),
                    module_view=modules,
                    cycle_view=cycles,
                    issue_views_view=views,
                    page_view=pages,
                    intake_view=intakes,
                    archive_in=archive_in,
                    close_in=close_in,
                    timezone=zone,
                    external_source=opt(external_source),
                    external_id=opt(external_id),
                ),
            )

        if not project_id:
            return missing(action, "project_id")

        if action == "retrieve":
            return client.get(f"{projects}/{project_id}")

        if action == "update":
            return client.patch(
                f"{projects}/{project_id}",
                body(
                    name=opt(name),
                    description=opt(description),
                    identifier=opt(identifier),
                    project_lead=opt(project_lead),
                    default_assignee=opt(default_assignee),
                    emoji=opt(emoji),
                    cover_image=opt(cover_image),
                    module_view=modules,
                    cycle_view=cycles,
                    issue_views_view=views,
                    page_view=pages,
                    intake_view=intakes,
                    archive_in=archive_in,
                    close_in=close_in,
                    timezone=zone,
                    external_source=opt(external_source),
                    external_id=opt(external_id),
                    default_state=opt(default_state),
                ),
            )

        if action == "delete":
            client.delete(f"{projects}/{project_id}")
            return None

        if action == "archive":
            client.post(f"{projects}/{project_id}/archive", {})
            return None

        if action == "unarchive":
            client.delete(f"{projects}/{project_id}/archive")
            return None

        stray = [part for part in (p.strip() for p in fields.split(",")) if part and part not in SUMMARY_FIELDS]
        if stray:
            return f"Error: fields does not take: {', '.join(stray)}. It takes: {', '.join(SUMMARY_FIELDS)}."
        return client.get(f"{projects}/{project_id}/summary", params=query(fields=csv(fields)))
