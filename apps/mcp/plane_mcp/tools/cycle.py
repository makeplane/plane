# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Cycles (time-boxed iterations) in a project."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.toolkit import (
    DEFAULT_PER_PAGE,
    WORKITEM_EXPAND_HINT,
    Action,
    body,
    build_annotations,
    build_description,
    coerce_list,
    dump_results,
    envelope,
    missing,
    needs,
    one_of,
    opt,
    page_params,
    page_size,
    per_page_error,
    query,
    workitem_page,
)

NAME = "cycle"
TITLE = "Cycles"

CYCLE_VIEWS = ("current", "upcoming", "completed", "draft", "incomplete")

ACTIONS = (
    Action(
        "list",
        ("project_id",),
        ("archived", "cycle_view", "cursor", "per_page", "order_by"),
        note="archived=true lists archived cycles; order_by applies only when neither archived nor cycle_view is given",
        read=True,
    ),
    Action("retrieve", ("project_id", "cycle_id"), note="an archived cycle is read with list archived=true", read=True),
    Action(
        "create",
        ("project_id", "name"),
        ("description", "start_date", "end_date", "owned_by", "timezone", "external_source", "external_id"),
        note="give both start_date and end_date or neither; owned_by defaults to the caller",
    ),
    Action(
        "update",
        ("project_id", "cycle_id"),
        ("name", "description", "start_date", "end_date", "owned_by", "timezone", "external_source", "external_id"),
        note="only the fields you pass are changed; to move the dates give both start_date and end_date; "
        "a cycle whose end_date has passed rejects edits",
    ),
    Action("delete", ("project_id", "cycle_id"), destructive=True),
    Action(
        "list_workitems",
        ("project_id", "cycle_id"),
        ("order_by", "cursor", "per_page", "expand", "fields"),
        read=True,
    ),
    Action(
        "manage_workitems",
        ("project_id", "cycle_id"),
        ("add_ids", "remove_ids"),
        note="pass at least one of add_ids or remove_ids; adds run first and skip ids that are not work items "
        "of this project, then removes run one by one; a cycle that has ended takes no adds; returns nothing, "
        "read back with list_workitems",
    ),
    Action(
        "transfer_workitems",
        ("project_id", "cycle_id", "new_cycle_id"),
        note=(
            "moves only the unfinished work items to new_cycle_id, which must not have ended; a source "
            "cycle whose end_date is still ahead is rejected, so complete it before transferring"
        ),
    ),
    Action(
        "complete",
        ("project_id", "cycle_id"),
        note="sets end_date to now; only a running cycle can be completed: one that has not started, has no "
        "dates or has already ended is refused",
    ),
    Action(
        "archive",
        ("project_id", "cycle_id"),
        note="only a cycle whose end_date has passed can be archived, so a running cycle is ended first; one "
        "that has not started or has no dates is refused",
    ),
    Action("unarchive", ("project_id", "cycle_id")),
)

FOOTER = (
    f"cycle_view is one of: {', '.join(CYCLE_VIEWS)}; it is ignored when archived is true. "
    "Dates are ISO 8601 (YYYY-MM-DD) and are whole days in the project's timezone; timezone is "
    "stored on the cycle and does not change how they are read. owned_by is a member id. " + WORKITEM_EXPAND_HINT
)


def _still_running(end_date: str | None) -> bool:
    """Whether a cycle has yet to end. Absent means open-ended, so it is still running.

    Compares instants, as Plane does when it refuses to archive a cycle whose
    end is not yet past: a cycle ending at 23:00 today is still running at
    02:00. A value without an offset is read as UTC.
    """
    if not end_date:
        return True
    try:
        end = datetime.fromisoformat(end_date)
    except ValueError:
        return end_date[:10] > date.today().isoformat()
    if end.tzinfo is None:
        end = end.replace(tzinfo=UTC)
    return end > datetime.now(UTC)


def _instant(value: str) -> datetime | None:
    """A date or date-time Plane sent, as an instant. A value without an offset is read as UTC."""
    try:
        instant = datetime.fromisoformat(value)
    except ValueError:
        return None
    return instant if instant.tzinfo else instant.replace(tzinfo=UTC)


def _not_started(cycle: dict[str, Any]) -> str | None:
    """Why this cycle cannot be ended now, or None when it has started.

    Ending a cycle means setting its end_date to now. Plane accepts that for a
    cycle that has no start or starts later, and the cycle then ends before it
    begins: Plane counts it as completed and refuses every edit from then on,
    its dates included.
    """
    start_date = cycle.get("start_date")
    if not start_date:
        return (
            "Error: this cycle has no dates, so it has not started and cannot be ended. "
            "Give it dates with update, or delete it."
        )
    start = _instant(start_date)
    if start is None or start > datetime.now(UTC):
        return (
            f"Error: this cycle has not started (start_date {start_date}), so it cannot be ended. "
            "Move its dates with update, or delete it."
        )
    return None


def _now() -> str:
    """The current instant in UTC, to the second.

    A date alone would read as midnight in the project's timezone, which can fall
    before the cycle's start. The instant is already past by the time Plane
    compares it, so the cycle then counts as ended.
    """
    return datetime.now(UTC).isoformat(timespec="seconds")


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Cycles (time-boxed iterations) in a project.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def cycle(
        action: Literal[
            "list",
            "retrieve",
            "create",
            "update",
            "delete",
            "list_workitems",
            "manage_workitems",
            "transfer_workitems",
            "complete",
            "archive",
            "unarchive",
        ],
        project_id: str = "",
        cycle_id: str = "",
        new_cycle_id: str = "",
        name: str = "",
        owned_by: str = "",
        description: str = "",
        start_date: str = "",
        end_date: str = "",
        timezone: str = "",
        cycle_view: str = "",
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
    ) -> dict[str, Any] | bool | str | None:
        client, workspace_slug = get_plane_client_context()

        if not project_id:
            return missing(action, "project_id")

        project = f"workspaces/{workspace_slug}/projects/{project_id}"

        if action == "list":
            if archived:
                return client.get(f"{project}/archived-cycles", params=page_params(cursor, per_page, order_by=order_by))
            if error := one_of("cycle_view", cycle_view, CYCLE_VIEWS):
                return error
            if cycle_view:
                per_page = page_size(cursor, per_page, DEFAULT_PER_PAGE)
                if error := per_page_error(per_page):
                    return error
                listed = client.get(
                    f"{project}/cycles", params=query(cycle_view=cycle_view, cursor=cursor, per_page=per_page)
                )
                # The current view answers a bare list rather than a page.
                if isinstance(listed, list):
                    return {"results": dump_results(listed, None)}
                return envelope(listed)
            return client.get(
                f"{project}/cycles-lite",
                params=query(cursor=cursor, per_page=page_size(cursor, per_page), order_by=order_by),
            )

        if action == "create":
            if error := needs(action, name=name):
                return error
            if bool(start_date) != bool(end_date):
                return "Error: action 'create' takes both start_date and end_date, or neither."
            return client.post(
                f"{project}/cycles",
                body(
                    name=name,
                    # An empty value makes Plane assign the caller.
                    owned_by=owned_by,
                    description=opt(description),
                    start_date=opt(start_date),
                    end_date=opt(end_date),
                    timezone=opt(timezone),
                    external_source=opt(external_source),
                    external_id=opt(external_id),
                    project_id=project_id,
                ),
            )

        if not cycle_id:
            return missing(action, "cycle_id")

        cycle_path = f"{project}/cycles/{cycle_id}"

        if action == "retrieve":
            return client.get(cycle_path)

        if action == "update":
            # Plane reads a pair of dates as whole days in the project's timezone, but a lone
            # date as midnight UTC: an end_date of today would end the cycle before today began.
            if bool(start_date) != bool(end_date):
                return "Error: action 'update' takes both start_date and end_date, or neither."
            return client.patch(
                cycle_path,
                body(
                    name=opt(name),
                    description=opt(description),
                    start_date=opt(start_date),
                    end_date=opt(end_date),
                    owned_by=opt(owned_by),
                    timezone=opt(timezone),
                    external_source=opt(external_source),
                    external_id=opt(external_id),
                ),
            )

        if action == "delete":
            client.delete(cycle_path)
            return None

        if action == "list_workitems":
            return workitem_page(
                client,
                f"{cycle_path}/cycle-issues",
                order_by=order_by,
                cursor=cursor,
                per_page=per_page,
                expand=expand,
                fields=fields,
            )

        if action == "manage_workitems":
            add = coerce_list(add_ids, name="add_ids")
            remove = coerce_list(remove_ids, name="remove_ids")
            if not add and not remove:
                return missing(action, "add_ids or remove_ids")
            if add:
                client.post(f"{cycle_path}/cycle-issues", {"issues": add})
            for workitem_id in remove or []:
                client.delete(f"{cycle_path}/cycle-issues/{workitem_id}")
            return None

        if action == "transfer_workitems":
            if not new_cycle_id:
                return missing(action, "new_cycle_id")
            client.post(f"{cycle_path}/transfer-issues", {"new_cycle_id": new_cycle_id})
            return None

        if action == "complete":
            if error := _not_started(client.get(cycle_path)):
                return error
            # A cycle is complete once its end_date has passed.
            return client.patch(cycle_path, {"end_date": _now()})

        if action == "archive":
            current = client.get(cycle_path)
            if _still_running(current.get("end_date")):
                if error := _not_started(current):
                    return error
                client.patch(cycle_path, {"end_date": _now()})
            client.post(f"{cycle_path}/archive", {})
            return True

        client.delete(f"{project}/archived-cycles/{cycle_id}/unarchive")
        return True
