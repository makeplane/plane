# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.views.base import BaseAPIView
from plane.billing.services.entitlements import company_dashboard_rejection
from plane.utils.company_dashboard import build_company_dashboard, company_dashboard_scope

PERIODS = ("30", "90")


class CompanyDashboardEndpoint(BaseAPIView):
    """Project and member figures over the workspaces the signed-in user administers.

    ``days`` is the period, 30 or 90; ``workspace`` narrows the report to one of them. The scope
    function is the authorization: there is no workspace in the URL for a role guard to check.
    """

    def get(self, request):
        days = request.query_params.get("days", PERIODS[0])
        if days not in PERIODS:
            return Response({"error": "days must be 30 or 90"}, status=status.HTTP_400_BAD_REQUEST)

        covered, excluded = company_dashboard_scope(request.user)
        slug = request.query_params.get("workspace")
        selected = [workspace for workspace in covered if not slug or workspace.slug == slug]
        if not selected:
            blocked = [workspace for workspace in excluded if not slug or workspace.slug == slug]
            body = (
                company_dashboard_rejection(blocked[0])
                if blocked
                else {"error": "You don't have the required permissions."}
            )
            return Response(body, status=status.HTTP_403_FORBIDDEN)

        report = build_company_dashboard(request.user, selected, int(days), timezone.now())
        return Response(
            {
                "days": int(days),
                "workspaces": [{"slug": workspace.slug, "name": workspace.name} for workspace in covered],
                "excluded_workspaces": [{"slug": workspace.slug, "name": workspace.name} for workspace in excluded],
                **report,
            },
            status=status.HTTP_200_OK,
        )
