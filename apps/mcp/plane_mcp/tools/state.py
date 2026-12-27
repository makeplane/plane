# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Workflow states within a project."""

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
    needs,
    one_of,
    opt,
    page_params,
)

NAME = "state"
TITLE = "Workflow states"

# The groups a state can be put in. Plane has a sixth, triage, which it owns.
SETTABLE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled")

ACTIONS = (
    Action("list", ("project_id",), ("cursor", "per_page"), read=True),
    Action("retrieve", ("project_id", "state_id"), read=True),
    Action(
        "create",
        ("project_id", "name", "color"),
        ("description", "group", "default", "external_source", "external_id"),
        note="a new state is placed after the existing ones; reposition it with update sequence",
    ),
    Action(
        "update",
        ("project_id", "state_id"),
        ("name", "color", "description", "sequence", "group", "default"),
        note="only the fields you pass are changed; to move the default, set default=true on the new state",
    ),
    Action("delete", ("project_id", "state_id"), destructive=True),
)

FOOTER = (
    f"group is one of: {', '.join(SETTABLE_GROUPS)}. color is a hex code such as #EF4444. "
    "A project also has a triage state, but Plane owns it: it cannot be created here and is "
    "not listed, and Triage is a reserved name."
)


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Workflow states within a project.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def state(
        action: Literal["list", "retrieve", "create", "update", "delete"],
        project_id: str = "",
        state_id: str = "",
        name: str = "",
        color: str = "",
        description: str = "",
        # 0 is a real sequence value, so it cannot use the 0 sentinel.
        sequence: float | None = None,
        group: str = "",
        # Tri-state: False is a meaningful value distinct from "not supplied".
        default: bool | None = None,
        external_source: str = "",
        external_id: str = "",
        cursor: str = "",
        per_page: int = 0,
    ) -> dict[str, Any] | str | None:
        client, workspace_slug = get_plane_client_context()

        if not project_id:
            return missing(action, "project_id")
        if error := one_of("group", group, SETTABLE_GROUPS):
            return error

        states = f"workspaces/{workspace_slug}/projects/{project_id}/states"

        if action == "list":
            return envelope(client.get(states, params=page_params(cursor, per_page)))

        if action == "create":
            if error := needs(action, name=name, color=color):
                return error
            return client.post(
                states,
                body(
                    name=name,
                    color=color,
                    group=opt(group),
                    description=opt(description),
                    default=default,
                    external_source=opt(external_source),
                    external_id=opt(external_id),
                ),
            )

        if not state_id:
            return missing(action, "state_id")

        if action == "retrieve":
            return client.get(f"{states}/{state_id}")

        if action == "update":
            # Plane accepts this and leaves the project with no default state, after
            # which it can no longer accept an intake item.
            if default is False and (client.get(f"{states}/{state_id}") or {}).get("default"):
                return (
                    "Error: this is the project's default state, and a project needs one. Set "
                    "default=true on the state that should replace it: Plane then clears this one."
                )
            return client.patch(
                f"{states}/{state_id}",
                body(
                    name=opt(name),
                    color=opt(color),
                    group=opt(group),
                    description=opt(description),
                    sequence=sequence,
                    default=default,
                ),
            )

        client.delete(f"{states}/{state_id}")
        return None
