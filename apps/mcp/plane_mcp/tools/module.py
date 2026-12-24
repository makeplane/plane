# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Modules (feature groupings) in a project."""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.toolkit import (
    WORKITEM_EXPAND_HINT,
    Action,
    body,
    build_annotations,
    build_description,
    coerce_list,
    missing,
    one_of,
    opt,
    page_params,
    page_size,
    query,
    workitem_page,
)

NAME = "module"
TITLE = "Modules"

STATUSES = ("backlog", "planned", "in-progress", "paused", "completed", "cancelled")

ACTIONS = (
    Action(
        "list",
        ("project_id",),
        ("archived", "cursor", "per_page", "order_by"),
        note="archived=true lists archived modules and ignores order_by",
        read=True,
    ),
    Action(
        "retrieve", ("project_id", "module_id"), note="an archived module is read with list archived=true", read=True
    ),
    Action(
        "create",
        ("project_id", "name"),
        ("description", "start_date", "target_date", "status", "lead", "members", "external_source", "external_id"),
    ),
    Action(
        "update",
        ("project_id", "module_id"),
        (
            "name",
            "description",
            "start_date",
            "target_date",
            "status",
            "lead",
            "members",
            "external_source",
            "external_id",
        ),
        note="only the fields you pass are changed; members replaces the whole list",
    ),
    Action("delete", ("project_id", "module_id"), destructive=True),
    Action(
        "list_workitems",
        ("project_id", "module_id"),
        ("order_by", "cursor", "per_page", "expand", "fields"),
        read=True,
    ),
    Action(
        "manage_workitems",
        ("project_id", "module_id"),
        ("add_ids", "remove_ids"),
        note="pass at least one of add_ids or remove_ids; adds run first and skip ids that are not work items "
        "of this project, then removes run one by one; returns nothing, read back with list_workitems",
    ),
    Action(
        "archive",
        ("project_id", "module_id"),
        note="only a module whose status is completed or cancelled can be archived",
    ),
    Action("unarchive", ("project_id", "module_id")),
)

FOOTER = (
    f"status is one of: {', '.join(STATUSES)}. Dates are ISO 8601 (YYYY-MM-DD). "
    "lead and members are member ids. " + WORKITEM_EXPAND_HINT
)


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Modules (feature groupings) in a project.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def module(
        action: Literal[
            "list",
            "retrieve",
            "create",
            "update",
            "delete",
            "list_workitems",
            "manage_workitems",
            "archive",
            "unarchive",
        ],
        project_id: str = "",
        module_id: str = "",
        name: str = "",
        description: str = "",
        start_date: str = "",
        target_date: str = "",
        status: str = "",
        lead: str = "",
        members: list[str] | None = None,
        archived: bool = False,
        add_ids: list[str] | None = None,
        remove_ids: list[str] | None = None,
        expand: str = "",
        fields: str = "",
        external_source: str = "",
        external_id: str = "",
        cursor: str = "",
        per_page: int = 0,
        order_by: str = "",
    ) -> dict[str, Any] | str | None:
        client, workspace_slug = get_plane_client_context()

        if not project_id:
            return missing(action, "project_id")

        if error := one_of("status", status, STATUSES):
            return error

        project = f"workspaces/{workspace_slug}/projects/{project_id}"

        if action == "list":
            if archived:
                return client.get(f"{project}/archived-modules", params=page_params(cursor, per_page))
            return client.get(
                f"{project}/modules-lite",
                params=query(cursor=cursor, per_page=page_size(cursor, per_page), order_by=order_by),
            )

        if action == "create":
            if not name:
                return missing(action, "name")
            return client.post(
                f"{project}/modules",
                body(
                    name=name,
                    description=opt(description),
                    start_date=opt(start_date),
                    target_date=opt(target_date),
                    status=opt(status),
                    lead=opt(lead),
                    members=coerce_list(members),
                    external_source=opt(external_source),
                    external_id=opt(external_id),
                ),
            )

        if not module_id:
            return missing(action, "module_id")

        module_path = f"{project}/modules/{module_id}"

        if action == "retrieve":
            return client.get(module_path)

        if action == "update":
            return client.patch(
                module_path,
                body(
                    name=opt(name),
                    description=opt(description),
                    start_date=opt(start_date),
                    target_date=opt(target_date),
                    status=opt(status),
                    lead=opt(lead),
                    members=coerce_list(members),
                    external_source=opt(external_source),
                    external_id=opt(external_id),
                ),
            )

        if action == "delete":
            client.delete(module_path)
            return None

        if action == "list_workitems":
            return workitem_page(
                client,
                f"{module_path}/module-issues",
                order_by=order_by,
                cursor=cursor,
                per_page=per_page,
                expand=expand,
                fields=fields,
            )

        if action == "manage_workitems":
            add = coerce_list(add_ids)
            remove = coerce_list(remove_ids)
            if not add and not remove:
                return missing(action, "add_ids or remove_ids")
            if add:
                client.post(f"{module_path}/module-issues", {"issues": add})
            for workitem_id in remove or []:
                client.delete(f"{module_path}/module-issues/{workitem_id}")
            return None

        if action == "archive":
            client.post(f"{module_path}/archive", {})
            return None

        client.delete(f"{project}/archived-modules/{module_id}/unarchive")
        return None
