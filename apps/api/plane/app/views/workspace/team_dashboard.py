# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from datetime import date, timedelta

# Django imports
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.views.base import BaseAPIView
from plane.billing.services.entitlements import team_dashboard_rejection, teams_rejection
from plane.db.models import Workspace
from plane.utils.company_dashboard import zone_of
from plane.utils.team_dashboard import build_team_dashboard

DEFAULT_DAYS = 30
MAX_DAYS = 366


class WorkspaceTeamDashboardEndpoint(BaseAPIView):
    """What each team and member of a workspace did from ``from`` to ``to``, both included.

    Without the two dates, the last 30 days in the viewer's timezone. Workspace admins only.
    """

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        rejection = teams_rejection(workspace) or team_dashboard_rejection(workspace)
        if rejection:
            return Response(rejection, status=status.HTTP_403_FORBIDDEN)

        now = timezone.now()
        params = (request.query_params.get("from"), request.query_params.get("to"))
        if params == (None, None):
            end = now.astimezone(zone_of(request.user.user_timezone)).date()
            start = end - timedelta(days=DEFAULT_DAYS - 1)
        else:
            try:
                start, end = (date.fromisoformat(value or "") for value in params)
            except ValueError:
                return Response({"error": "from and to must be dates"}, status=status.HTTP_400_BAD_REQUEST)
            if not 0 <= (end - start).days < MAX_DAYS:
                return Response(
                    {"error": f"The range must run forward and hold at most {MAX_DAYS} days"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        report = build_team_dashboard(request.user, workspace, start, end, now)
        return Response({"from": start.isoformat(), "to": end.isoformat(), **report}, status=status.HTTP_200_OK)
