# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The external API's way into the role access matrix.

While the matrix is off for a workspace the endpoint keeps the permission class it always had.
"""

from rest_framework.permissions import BasePermission


def capability_permission(capability: str, fallback: type[BasePermission]) -> type[BasePermission]:
    class CapabilityPermission(BasePermission):
        def has_permission(self, request, view):
            # Imported here: these modules import the billing services, which import this package.
            from plane.db.models import Project
            from plane.utils.access_policy import role_access_matrix_enabled
            from plane.utils.project_roles import has_project_capability

            project = (
                Project.objects.select_related("workspace")
                .filter(pk=view.project_id, workspace__slug=view.workspace_slug)
                .first()
            )
            if project is None or not role_access_matrix_enabled(project.workspace):
                return fallback().has_permission(request, view)
            return request.user.is_authenticated and has_project_capability(request.user, project, capability)

    return CapabilityPermission
