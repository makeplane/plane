# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Relations between work items.

The API has one relations route, answering GET (every relation of a work item)
and POST (add relations of one type).
"""

from __future__ import annotations

from typing import Any, Literal

from fastmcp import FastMCP

from plane_mcp.client import get_plane_client_context
from plane_mcp.toolkit import Action, build_annotations, build_description, coerce_list, missing, needs, one_of

NAME = "workitem_relation"
TITLE = "Work item relations"

RELATION_TYPES = (
    "blocking",
    "blocked_by",
    "duplicate",
    "relates_to",
    "start_before",
    "start_after",
    "finish_before",
    "finish_after",
)

ACTIONS = (
    Action(
        "list",
        ("project_id", "workitem_id"),
        note="answers one list per relation type, each entry a {project_id, issue_id} pair",
        read=True,
    ),
    Action(
        "create",
        ("project_id", "workitem_id", "relation_type", "related_workitem_ids"),
        note="relates workitem_id to each of related_workitem_ids; they may belong to other projects. "
        "Answers the relations of that type to those ids, whether this call made them or they were "
        "there already; an id Plane does not know is left out",
    ),
)

FOOTER = f"relation_type: {', '.join(RELATION_TYPES)}. Relations cannot be removed or retyped through this API."


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name=NAME,
        description=build_description("Relations between work items.", ACTIONS, FOOTER),
        annotations=build_annotations(TITLE, ACTIONS),
    )
    def workitem_relation(
        action: Literal["list", "create"],
        project_id: str = "",
        workitem_id: str = "",
        relation_type: str = "",
        related_workitem_ids: list[str] | None = None,
    ) -> dict[str, Any] | list[Any] | str:
        client, workspace_slug = get_plane_client_context()

        if error := needs(action, project_id=project_id, workitem_id=workitem_id):
            return error

        relations = f"workspaces/{workspace_slug}/projects/{project_id}/work-items/{workitem_id}/relations"

        if action == "list":
            return client.get(relations)

        if not relation_type:
            return missing(action, "relation_type")
        if error := one_of("relation_type", relation_type, RELATION_TYPES):
            return error
        related = coerce_list(related_workitem_ids, name="related_workitem_ids")
        if not related:
            return missing(action, "related_workitem_ids")

        created = client.post(relations, {"relation_type": relation_type, "issues": [str(i) for i in related]})
        # The API answers with the matching relations, new or not.
        return created if created is not None else []
