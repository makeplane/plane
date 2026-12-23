# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from plane.db.models import WorkspaceMember, ProjectMember
from functools import wraps
from rest_framework.response import Response
from rest_framework import status

from enum import Enum


class ROLE(Enum):
    ADMIN = 20
    MANAGER = 18
    MEMBER = 15
    GUEST = 5


def _capability_allowed(request, kwargs, level, capability) -> bool:
    """Whether the caller may do a configurable capability for the URL's workspace or project."""
    # Imported here: the project roles module imports the billing services, which import this package.
    from plane.db.models import Project, Workspace
    from plane.utils.project_roles import has_project_capability, has_workspace_capability

    if level == "WORKSPACE":
        workspace = Workspace.objects.filter(slug=kwargs["slug"]).first()
        return workspace is not None and has_workspace_capability(request.user, workspace, capability)

    project = (
        Project.objects.select_related("workspace")
        .filter(pk=kwargs["project_id"], workspace__slug=kwargs["slug"])
        .first()
    )
    return project is not None and has_project_capability(request.user, project, capability)


def allow_permission(allowed_roles=None, level="PROJECT", creator=False, model=None, capability=None):
    """Guard a view method by role, or by a configurable capability.

    With ``capability`` set, ``allowed_roles`` is ignored and the answer comes from the role-access
    matrix (baseline when the flag is off). The creator rule still applies first, as before.
    """

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(instance, request, *args, **kwargs):
            # Check for creator if required
            if creator and model:
                # check if the user is part of the workspace or not
                if not WorkspaceMember.objects.filter(
                    member=request.user,
                    workspace__slug=kwargs["slug"],
                    is_active=True,
                ).exists():
                    return Response(
                        {"error": "You don't have the required permissions."},
                        status=status.HTTP_403_FORBIDDEN,
                    )

                # project-level creator access also requires active membership of the URL project
                if (
                    level != "WORKSPACE"
                    and not ProjectMember.objects.filter(
                        member=request.user,
                        workspace__slug=kwargs["slug"],
                        project_id=kwargs["project_id"],
                        is_active=True,
                    ).exists()
                ):
                    return Response(
                        {"error": "You don't have the required permissions."},
                        status=status.HTTP_403_FORBIDDEN,
                    )

                obj = model.objects.filter(id=kwargs["pk"], created_by=request.user).exists()
                if obj:
                    return view_func(instance, request, *args, **kwargs)

            if capability is not None:
                if _capability_allowed(request, kwargs, level, capability):
                    return view_func(instance, request, *args, **kwargs)
                return Response(
                    {"error": "You don't have the required permissions."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            # Convert allowed_roles to their values if they are enum members
            allowed_role_values = [role.value if isinstance(role, ROLE) else role for role in allowed_roles]
            # a manager may do whatever a member may
            if ROLE.MEMBER.value in allowed_role_values:
                allowed_role_values.append(ROLE.MANAGER.value)

            # Check role permissions
            if level == "WORKSPACE":
                if WorkspaceMember.objects.filter(
                    member=request.user,
                    workspace__slug=kwargs["slug"],
                    role__in=allowed_role_values,
                    is_active=True,
                ).exists():
                    return view_func(instance, request, *args, **kwargs)
            else:
                is_user_has_allowed_role = ProjectMember.objects.filter(
                    member=request.user,
                    workspace__slug=kwargs["slug"],
                    project_id=kwargs["project_id"],
                    role__in=allowed_role_values,
                    is_active=True,
                ).exists()

                # Return if the user has the allowed role else if they are workspace admin and part of the project regardless of the role # noqa: E501
                if is_user_has_allowed_role:
                    return view_func(instance, request, *args, **kwargs)
                elif (
                    ProjectMember.objects.filter(
                        member=request.user,
                        workspace__slug=kwargs["slug"],
                        project_id=kwargs["project_id"],
                        is_active=True,
                    ).exists()
                    and WorkspaceMember.objects.filter(
                        member=request.user,
                        workspace__slug=kwargs["slug"],
                        role=ROLE.ADMIN.value,
                        is_active=True,
                    ).exists()
                ):
                    return view_func(instance, request, *args, **kwargs)

            # Return permission denied if no conditions are met
            return Response(
                {"error": "You don't have the required permissions."},
                status=status.HTTP_403_FORBIDDEN,
            )

        return _wrapped_view

    return decorator


def issue_hidden_from_guest(request, slug, project_id, issue_id):
    """Return True when the caller is a *restricted* project guest who must not
    see the given issue's data or sub-resources.

    A project member with role GUEST on a project whose
    ``guest_view_all_features`` is disabled may only see issues they created,
    the same rule issue detail applies. Issue sub-resource endpoints
    (attachments, activity, comments, reactions, versions, relations) apply it
    through this helper.

    Ownership is checked with ``Issue.objects`` (like issue detail), so the
    guest's own archived, draft and triage issues stay visible.

    Returns False for admins, members, unrestricted guests, and for the guest's
    own issues. Callers should translate a True result into a 403.
    """
    from plane.db.models import Issue

    is_restricted_guest = ProjectMember.objects.filter(
        workspace__slug=slug,
        project_id=project_id,
        member=request.user,
        role=ROLE.GUEST.value,
        is_active=True,
        project__guest_view_all_features=False,
    ).exists()
    if not is_restricted_guest:
        return False

    owns_issue = Issue.objects.filter(
        pk=issue_id,
        workspace__slug=slug,
        project_id=project_id,
        created_by=request.user,
    ).exists()
    return not owns_issue
