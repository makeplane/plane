# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Change history for a work item.

Both actions return the API's JSON as it is: an activity's `epoch` can be fractional.
"""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.toolkit import Action, build_annotations, build_description, envelope, missing, needs, page_params

NAME = "workitem_activity"
TITLE = "Work item activity"

ACTIONS = (
    Action("list", ("project_id", "workitem_id"), ("cursor", "per_page"), read=True),
    Action("retrieve", ("project_id", "workitem_id", "activity_id"), read=True),
)

FOOTER = ""


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Change history for a work item.", ACTIONS),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def workitem_activity(
        action: Literal["list", "retrieve"],
        project_id: str = "",
        workitem_id: str = "",
        activity_id: str = "",
        cursor: str = "",
        per_page: int = 0,
    ) -> dict[str, Any] | str:
        client, workspace_slug = get_plane_client_context()

        if error := needs(action, project_id=project_id, workitem_id=workitem_id):
            return error

        base = f"workspaces/{workspace_slug}/projects/{project_id}/work-items/{workitem_id}/activities"

        if action == "list":
            return envelope(client.get(base, params=page_params(cursor, per_page)))

        if not activity_id:
            return missing(action, "activity_id")
        return client.get(f"{base}/{activity_id}")
