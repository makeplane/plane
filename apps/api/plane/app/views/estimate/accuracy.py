# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from ..base import BaseAPIView
from plane.app.permissions import ROLE, allow_permission
from plane.billing.services.entitlements import estimate_accuracy_rejection, estimate_spend_rejection
from plane.db.models import Estimate, Project
from plane.db.models.estimate import EstimateType
from plane.utils.estimate_accuracy import build_estimate_accuracy
from plane.utils.estimate_readings import estimate_readings, rolled_up_parent_ids, spend_readings
from plane.utils.member_rates import can_see_auto_cost
from plane.utils.project_dashboard import visible_work_items


def _report(user, project, estimate):
    issues = list(
        visible_work_items(project, user)
        .filter(state__group="completed")
        .order_by("sequence_id")
        .values("id", "name", "sequence_id")
    )
    parent_ids = rolled_up_parent_ids(project, estimate)
    issues = [issue for issue in issues if issue["id"] not in parent_ids]

    issue_ids = [issue["id"] for issue in issues]
    estimates = estimate_readings(project, estimate, issue_ids)
    spends = spend_readings(project, estimate, issue_ids)
    return build_estimate_accuracy(
        estimate.type,
        [
            {
                "id": str(issue["id"]),
                "name": issue["name"],
                "sequence_id": issue["sequence_id"],
                "estimate": estimates.get(issue["id"]),
                "spend": spends.get(issue["id"]),
            }
            for issue in issues
        ],
    )


class ProjectEstimateAccuracyEndpoint(BaseAPIView):
    """How accurate a project's estimates were for one attribute, read by the project dashboard.

    ``estimate_id`` picks the attribute. Without it the primary attribute is used. Cost is only
    reported to those who may read members' rates, and a guest without the "view all" setting only
    counts the work items they created.
    """

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        project = Project.objects.select_related("workspace").filter(pk=project_id, workspace__slug=slug).first()
        if project is None:
            return Response({"error": "Project not found"}, status=status.HTTP_404_NOT_FOUND)
        rejection = estimate_accuracy_rejection(project.workspace) or estimate_spend_rejection(project.workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        estimates = list(Estimate.objects.filter(project_id=project_id, last_used=True).order_by("created_at"))
        requested = request.query_params.get("estimate_id")
        if requested:
            selected = next((estimate for estimate in estimates if str(estimate.id) == requested), None)
            if selected is None:
                return Response({"error": "Attribute not found"}, status=status.HTTP_400_BAD_REQUEST)
        else:
            selected = next((estimate for estimate in estimates if estimate.id == project.estimate_id), None)
            selected = selected or (estimates[0] if estimates else None)

        visible = not (
            selected is not None and selected.type == EstimateType.COST and not can_see_auto_cost(request.user, project)
        )
        return Response(
            {
                "attributes": [
                    {
                        "id": str(estimate.id),
                        "name": estimate.name,
                        "type": estimate.type,
                        "is_primary": estimate.id == project.estimate_id,
                        "time_unit": estimate.time_unit,
                        "currency": estimate.currency,
                    }
                    for estimate in estimates
                ],
                "selected_attribute_id": str(selected.id) if selected else None,
                "visible": visible,
                "project_identifier": project.identifier,
                "report": _report(request.user, project, selected) if selected and visible else None,
            },
            status=status.HTTP_200_OK,
        )
