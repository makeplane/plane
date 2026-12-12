# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from zoneinfo import ZoneInfo

# Django imports
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.views.base import BaseAPIView
from plane.billing.services.entitlements import project_dashboard_rejection
from plane.db.models import Project
from plane.utils.project_dashboard import project_dashboard_figures, visible_work_items


class ProjectDashboardEndpoint(BaseAPIView):
    """Work item figures of a project, read by the project dashboard."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        project = Project.objects.select_related("workspace").filter(pk=project_id, workspace__slug=slug).first()
        if project is None:
            return Response({"error": "Project not found"}, status=status.HTTP_404_NOT_FOUND)
        rejection = project_dashboard_rejection(project.workspace)
        if rejection is not None:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        # "today" is the project's day, so a due date turns overdue at the team's midnight
        today = timezone.now().astimezone(ZoneInfo(project.timezone or "UTC")).date()
        figures = project_dashboard_figures(visible_work_items(project, request.user), today)
        return Response(figures, status=status.HTTP_200_OK)
