# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Work items: the core issue/task record.

Every action here goes through the project-scoped `/work-items/` routes, plus
the workspace-level search and by-identifier lookups.
"""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP
from fastmcp.utilities.logging import get_logger
from fastmcp.utilities.types import Image

from plane_mcp.client import HttpError, get_plane_client_context
from plane_mcp.toolkit import (
    WORKITEM_EXPAND_HINT,
    Action,
    body,
    build_annotations,
    build_description,
    coerce_list,
    csv,
    dump_results,
    expand_error,
    ids_of,
    missing,
    one_of,
    opt,
    page_params,
    rich_text,
    workitem_page,
)
from plane_mcp.toolkit import query as query_params

logger = get_logger(__name__)

NAME = "workitem"
TITLE = "Work items"

PRIORITIES = ("urgent", "high", "medium", "low", "none")

# What create and update may set: the fields the API's work item serializer accepts.
# is_draft is fixed when an item is created.
WRITE_FIELDS = (
    "name",
    "assignees",
    "labels",
    "point",
    "description_html",
    "description_stripped",
    "priority",
    "start_date",
    "target_date",
    "sort_order",
    "parent",
    "state",
    "external_source",
    "external_id",
)
QUERY_FIELDS = ("order_by", "per_page", "cursor", "expand", "fields", "external_id", "external_source")

ACTIONS = (
    Action(
        "list",
        ("project_id",),
        QUERY_FIELDS,
        note="external_id and external_source must be given together; they return the one matching item",
        read=True,
    ),
    Action("retrieve", ("project_id", "workitem_id"), ("expand", "fields"), read=True),
    Action(
        "retrieve_by_identifier",
        ("workitem_identifier",),
        ("expand", "fields"),
        note="identifier is PROJECT-N, e.g. ENG-42",
        read=True,
    ),
    Action(
        "search",
        ("query",),
        ("project_id", "limit"),
        note="matches name, sequence number and project identifier across the workspace, or one project "
        "with project_id; answers up to limit matches (10 unless set), each with its project and sequence id",
        read=True,
    ),
    Action(
        "create",
        ("project_id", "name"),
        (*(field for field in WRITE_FIELDS[1:] if field != "sort_order"), "is_draft"),
        note="a new item is placed last in its state; reposition it with update sort_order",
    ),
    Action("update", ("project_id", "workitem_id"), WRITE_FIELDS, note="only the fields you pass are changed"),
    Action("delete", ("project_id", "workitem_id"), destructive=True),
    Action(
        "manage_assignee",
        ("project_id", "workitem_id"),
        ("add_user_id", "remove_user_id"),
        note="each takes one id or several; the list is merged, not replaced, and removals apply first",
    ),
    Action(
        "manage_label",
        ("project_id", "workitem_id"),
        ("add_label_id", "remove_label_id"),
        note="each takes one id or several; the list is merged, not replaced, and removals apply first",
    ),
)

FOOTER = (
    f"priority: {', '.join(PRIORITIES)}.\n"
    "There is no query language on this server and list cannot filter. To narrow, use search "
    "with a text query, set order_by on list, or ask for just the columns you need with fields "
    "and read the rest off the page.\n"
    f"{WORKITEM_EXPAND_HINT}\n"
    "UUID fields (assignees, labels, state, parent) need UUIDs -- list the relevant "
    "resource first if you only have a name. Assignees are project members or admins, not guests.\n"
    "description_stripped is plain text and is wrapped into HTML on save; description_html wins "
    "if both are given.\n"
    "To clear a field on update: assignees=[] or labels=[], and start_date=null, "
    "target_date=null or parent=null. A field you leave out is not changed.\n"
    "fields is a sparse fieldset: use `project`, not project_id, and `description_html`, not "
    "description.\n"
)


def _null_if_spelled(value: str | None) -> str | None:
    """None for a null that arrived as text ("null", "None").

    Clients that encode every argument as a string send `parent="null"` meaning
    null. The coercion middleware leaves it alone because the field accepts
    strings, and Plane then rejects it as an invalid UUID or date -- so the clear
    never happens. None of these fields can hold that text, so reading it as null
    loses nothing.
    """
    if isinstance(value, str) and value.strip().lower() in ("null", "none"):
        return None
    return value


def _by_external_id(
    client, workspace_slug: str, project_id: str, external_id: str, external_source: str, expand: str, fields: str
) -> dict:
    """The work item with this external id, as a one-item page.

    With both external_id and external_source the API answers one work item
    rather than a page, and a 404 when none matches.
    """
    try:
        item = client.get(
            f"workspaces/{workspace_slug}/projects/{project_id}/work-items",
            params=page_params(
                external_id=external_id, external_source=external_source, expand=csv(expand), fields=csv(fields)
            ),
        )
    except HttpError as exc:
        if exc.status_code != 404:
            raise
        return _page([])
    return _page([item])


def _only(item: Any, fields: str) -> Any:
    """The item, cut down to `fields` when given.

    Keeps to the columns asked for even if the API answers with more.
    """
    return dump_results([item], fields)[0] if fields else item


def _page(items: list[Any]) -> dict[str, Any]:
    """A complete page holding `items`: there is nothing before or after it."""
    return {
        "results": items,
        "total_count": len(items),
        "count": len(items),
        "next_cursor": None,
        "prev_cursor": None,
        "next_page_results": False,
        "prev_page_results": False,
    }


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Work items -- issues and tasks.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def workitem(  # noqa: PLR0911, PLR0912 - one branch per action is the point
        action: Literal[
            "list",
            "retrieve",
            "retrieve_by_identifier",
            "search",
            "create",
            "update",
            "delete",
            "manage_assignee",
            "manage_label",
        ],
        project_id: str = "",
        workitem_id: str = "",
        workitem_identifier: str = "",
        query: str = "",
        name: str = "",
        assignees: list[str] | None = None,
        labels: list[str] | None = None,
        # 0 is a real estimate and a real position, so neither can use the 0 sentinel.
        point: int | None = None,
        description_html: str = "",
        description_stripped: str = "",
        priority: str = "",
        start_date: str | None = "",
        target_date: str | None = "",
        sort_order: float | None = None,
        parent: str | None = "",
        state: str = "",
        add_user_id: list[str] | None = None,
        remove_user_id: list[str] | None = None,
        add_label_id: list[str] | None = None,
        remove_label_id: list[str] | None = None,
        external_source: str = "",
        external_id: str = "",
        order_by: str = "",
        expand: str = "",
        fields: str = "",
        cursor: str = "",
        per_page: int = 0,
        limit: int = 0,
        # Only meaningful on create: the API fixes the flag when the item is made.
        is_draft: bool | None = None,
    ) -> Image | dict[str, Any] | list[Any] | str | None:
        client, workspace_slug = get_plane_client_context()

        if error := one_of("priority", priority, PRIORITIES):
            return error
        if error := expand_error(expand):
            return error

        clearable_args = (start_date, target_date, parent)

        def write_payload() -> dict[str, Any]:
            """The fields the caller supplied, and no others."""
            start_date, target_date, parent = map(_null_if_spelled, clearable_args)
            payload = {
                "name": opt(name),
                "assignees": coerce_list(assignees, name="assignees"),
                "labels": coerce_list(labels, name="labels"),
                "point": point,
                "description_html": rich_text(description_html, description_stripped),
                "priority": opt(priority),
                "start_date": opt(start_date),
                "target_date": opt(target_date),
                "sort_order": sort_order,
                "external_source": opt(external_source),
                "external_id": opt(external_id),
                "parent": opt(parent),
                "state": opt(state),
            }
            supplied = {field: value for field, value in payload.items() if value is not None}
            # null clears these; "" (the default) leaves them alone.
            clearable = {"start_date": start_date, "target_date": target_date, "parent": parent}
            return supplied | {field: None for field, value in clearable.items() if value is None}

        if action == "search":
            if not query:
                return missing(action, "query")
            return client.get(
                f"workspaces/{workspace_slug}/work-items/search",
                params=page_params(search=query, project_id=project_id, limit=limit),
            )

        if action == "retrieve_by_identifier":
            if not workitem_identifier:
                return missing(action, "workitem_identifier")
            head, _, sequence = workitem_identifier.rpartition("-")
            # The project identifier becomes a path segment, so it may hold nothing a path reads.
            if not head or not sequence.isdigit() or any(char in head for char in "/\\?#%.") or " " in head:
                return (
                    f"Error: invalid work item identifier {workitem_identifier!r}. "
                    "Expected PROJECT-N, for example ENG-42."
                )
            return _only(
                client.get(
                    f"workspaces/{workspace_slug}/work-items/{head}-{int(sequence)}",
                    params=query_params(expand=csv(expand), fields=csv(fields)),
                ),
                fields,
            )

        if not project_id:
            return missing(action, "project_id")

        if action == "list":
            if bool(external_id) != bool(external_source):
                return "Error: external_id and external_source must be given together."
            if external_id:
                return _by_external_id(client, workspace_slug, project_id, external_id, external_source, expand, fields)
            return workitem_page(
                client,
                f"workspaces/{workspace_slug}/projects/{project_id}/work-items",
                order_by=order_by,
                cursor=cursor,
                per_page=per_page,
                expand=expand,
                fields=fields,
            )

        if action == "create":
            if not name:
                return missing(action, "name")
            return client.post(
                f"workspaces/{workspace_slug}/projects/{project_id}/work-items",
                body(**write_payload(), is_draft=is_draft),
            )

        if not workitem_id:
            return missing(action, "workitem_id")

        if action == "retrieve":
            return _only(
                client.get(
                    f"workspaces/{workspace_slug}/projects/{project_id}/work-items/{workitem_id}",
                    params=query_params(expand=csv(expand), fields=csv(fields)),
                ),
                fields,
            )

        if action == "update":
            return client.patch(
                f"workspaces/{workspace_slug}/projects/{project_id}/work-items/{workitem_id}", write_payload()
            )

        if action == "delete":
            client.delete(f"workspaces/{workspace_slug}/projects/{project_id}/work-items/{workitem_id}")
            return None

        # manage_assignee / manage_label: read the current set, mutate it, write it back.
        add, remove, field, subject = (
            (add_user_id, remove_user_id, "assignees", "user")
            if action == "manage_assignee"
            else (add_label_id, remove_label_id, "labels", "label")
        )
        if not add and not remove:
            return missing(action, f"add_{subject}_id or remove_{subject}_id")
        # Either side takes one id or several, so adding three assignees is one call.
        adding = coerce_list(add, name=f"add_{subject}_id") or []
        removing = coerce_list(remove, name=f"remove_{subject}_id") or []
        current = client.get(f"workspaces/{workspace_slug}/projects/{project_id}/work-items/{workitem_id}")
        ids = [value for value in ids_of(current.get(field)) if value not in removing]
        ids += [value for value in adding if value not in ids]
        return client.patch(f"workspaces/{workspace_slug}/projects/{project_id}/work-items/{workitem_id}", {field: ids})
