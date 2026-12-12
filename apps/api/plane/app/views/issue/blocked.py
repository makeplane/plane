# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db.models import Exists, OuterRef, Q

# Third Party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.billing.services.entitlements import task_blocking_rejection
from plane.db.models import Issue, ProjectMember, Workspace
from plane.utils.issue_blocking import RESOLVED_STATE_GROUPS, open_blocking_relations

from .. import BaseAPIView


def visible_work_items(user, slug):
    """Work items the user may read: their projects, and for a restricted guest only their own."""
    membership = ProjectMember.objects.filter(project_id=OuterRef("project_id"), member=user, is_active=True)
    full_access = membership.filter(~Q(role=ROLE.GUEST.value) | Q(project__guest_view_all_features=True))
    return Issue.objects.filter(Exists(membership), workspace__slug=slug).filter(
        Q(created_by=user) | Exists(full_access)
    )


def work_item_summary(issue):
    return {
        "id": str(issue.id),
        "name": issue.name,
        "sequence_id": issue.sequence_id,
        "project_id": str(issue.project_id),
        "project_identifier": issue.project.identifier,
    }


class BlockedWorkItemsEndpoint(BaseAPIView):
    """Every open block the user can see, keyed by work item: what it waits for and what waits for it."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        if task_blocking_rejection(workspace) is not None:
            return Response({}, status=status.HTTP_200_OK)

        visible = visible_work_items(request.user, slug)
        relations = (
            open_blocking_relations()
            .filter(
                issue_id__in=visible.exclude(state__group__in=RESOLVED_STATE_GROUPS).values("id"),
            )
            .select_related("issue", "issue__project", "related_issue", "related_issue__project")
            .order_by("related_issue__sequence_id")
        )
        readable = set(visible.filter(id__in=relations.values("related_issue_id")).values_list("id", flat=True))

        blocks = {}

        def sides(issue_id):
            return blocks.setdefault(str(issue_id), {"blocked_by": [], "blocking": []})

        for relation in relations:
            if relation.related_issue_id in readable:
                sides(relation.issue_id)["blocked_by"].append(work_item_summary(relation.related_issue))
                sides(relation.related_issue_id)["blocking"].append(work_item_summary(relation.issue))
            else:
                sides(relation.issue_id)["blocked_by"].append({"id": None})
        return Response(blocks, status=status.HTTP_200_OK)
