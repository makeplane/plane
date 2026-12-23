# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Access state of a workspace, read by the web app to decide whether to show the lockout page."""

from rest_framework import status
from rest_framework.response import Response

from plane.app.permissions import ROLE
from plane.app.views.base import BaseAPIView
from plane.billing.services.access import gate_enabled, trial_ends_at
from plane.billing.services.entitlements import workspace_access_state
from plane.db.models import Workspace, WorkspaceMember

NOT_A_MEMBER = {"error": "You are not a member of this workspace."}
WORKSPACE_NOT_FOUND = {"error": "Workspace not found."}


class WorkspaceAccessStatusEndpoint(BaseAPIView):
    """State, trial end and whether the caller is an admin. Open to a locked workspace."""

    # The lockout page itself must load while the workspace is locked.
    workspace_access_exempt = True

    def get(self, request, slug):
        workspace = Workspace.objects.filter(slug=slug).first()
        if workspace is None:
            return Response(WORKSPACE_NOT_FOUND, status=status.HTTP_404_NOT_FOUND)

        membership = WorkspaceMember.objects.filter(
            workspace=workspace, member=request.user, is_active=True
        ).first()
        if membership is None:
            # No state in the body for a non-member.
            return Response(NOT_A_MEMBER, status=status.HTTP_403_FORBIDDEN)

        gate = gate_enabled()
        return Response(
            {
                "state": workspace_access_state(workspace),
                "trial_ends_at": trial_ends_at(workspace).isoformat() if gate else None,
                "is_admin": membership.role == ROLE.ADMIN.value,
            },
            status=status.HTTP_200_OK,
        )
