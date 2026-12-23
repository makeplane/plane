# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Workspace restriction of the role access matrix, and the caller's effective capabilities (Task 7)."""

# Django imports
from django.db import transaction

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.app.views.base import BaseAPIView
from plane.db.models import Project, Workspace, WorkspaceAccessPolicy, WorkspaceMember
from plane.utils.access_policy import (
    CAPABILITIES,
    ROLES,
    effective_map,
    instance_ceiling,
    parse_rows,
    role_access_matrix_enabled,
)
from plane.utils.project_roles import manager_role_enabled, project_capability_map

FLAG_OFF_MESSAGE = "The role access matrix is not included in this workspace's plan."


def _matrix(workspace):
    """Every capability x role: the workspace's value (default allowed) and the instance ceiling."""
    stored = {
        (row.capability, row.role): row.allowed for row in WorkspaceAccessPolicy.objects.filter(workspace=workspace)
    }
    return [
        {
            "capability": capability,
            "role": role,
            "allowed": stored.get((capability, role), True),
            "ceiling": instance_ceiling(capability, role),
            "stored": (capability, role) in stored,
        }
        for capability in CAPABILITIES
        for role in ROLES
    ]


class WorkspaceAccessPolicyEndpoint(BaseAPIView):
    """Workspace admins restrict roles below the instance ceiling. A workspace can never exceed it."""

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        return Response(
            {"enabled": role_access_matrix_enabled(workspace), "rows": _matrix(workspace)},
            status=status.HTTP_200_OK,
        )

    @allow_permission([ROLE.ADMIN], level="WORKSPACE")
    def put(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        if not role_access_matrix_enabled(workspace):
            return Response({"error": FLAG_OFF_MESSAGE}, status=status.HTTP_403_FORBIDDEN)

        rows = request.data.get("rows") if isinstance(request.data, dict) else None
        parsed, error = parse_rows(rows)
        if error:
            return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)

        for capability, role, allowed in parsed:
            if role == ROLE.ADMIN.value and not allowed:
                return Response(
                    {"error": "The admin role cannot be restricted."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if allowed and not instance_ceiling(capability, role):
                return Response(
                    {"error": f"{capability} for role {role} is above the instance ceiling."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        with transaction.atomic():
            for capability, role, allowed in parsed:
                WorkspaceAccessPolicy.objects.update_or_create(
                    workspace=workspace, capability=capability, role=role, defaults={"allowed": allowed}
                )

        return Response(
            {"enabled": True, "rows": _matrix(workspace)},
            status=status.HTTP_200_OK,
        )


class WorkspaceEffectiveAccessEndpoint(BaseAPIView):
    """The caller's workspace-level capabilities, after the ceiling and the workspace restriction."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST], level="WORKSPACE")
    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        role = (
            WorkspaceMember.objects.filter(workspace=workspace, member=request.user, is_active=True)
            .values_list("role", flat=True)
            .first()
        )
        if role is None:
            return Response({"error": "Not a workspace member."}, status=status.HTTP_403_FORBIDDEN)
        capabilities = effective_map(workspace, role, manager_enabled=False)
        return Response(
            # while the matrix is off the web keeps its own role checks
            {"enabled": role_access_matrix_enabled(workspace), "capabilities": capabilities},
            status=status.HTTP_200_OK,
        )


class ProjectEffectiveAccessEndpoint(BaseAPIView):
    """The caller's capabilities in one project, from their project role."""

    @allow_permission([ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST])
    def get(self, request, slug, project_id):
        project = Project.objects.select_related("workspace").get(pk=project_id, workspace__slug=slug)
        return Response(
            {
                "enabled": role_access_matrix_enabled(project.workspace),
                # some rules are only read while the plan has the manager role
                "manager_role_enabled": manager_role_enabled(project.workspace),
                "capabilities": project_capability_map(request.user, project),
            },
            status=status.HTTP_200_OK,
        )
