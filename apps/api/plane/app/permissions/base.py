# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db.models import Prefetch, Q

from plane.db.models import Issue, IssueRelation, WorkspaceMember, ProjectMember
from functools import wraps
from rest_framework.response import Response
from rest_framework import status

from enum import Enum


class ROLE(Enum):
    ADMIN = 20
    MEMBER = 15
    GUEST = 5


def allow_permission(allowed_roles, level="PROJECT", creator=False, model=None):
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

            # Convert allowed_roles to their values if they are enum members
            allowed_role_values = [role.value if isinstance(role, ROLE) else role for role in allowed_roles]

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
    return issue_hidden_from_guest_user(request.user.id, project_id, issue_id, slug=slug)


def issue_hidden_from_guest_user(user_id, project_id, issue_id, slug=None):
    """``issue_hidden_from_guest`` for a user id instead of a request, for code
    without one (e.g. background tasks deciding who to notify). ``slug``, when
    given, also scopes both lookups to that workspace.
    """
    from plane.db.models import Issue

    scope = {"project_id": project_id}
    if slug is not None:
        scope["workspace__slug"] = slug

    is_restricted_guest = ProjectMember.objects.filter(
        **scope,
        member_id=user_id,
        role=ROLE.GUEST.value,
        is_active=True,
        project__guest_view_all_features=False,
    ).exists()
    if not is_restricted_guest:
        return False

    owns_issue = Issue.objects.filter(pk=issue_id, created_by_id=user_id, **scope).exists()
    return not owns_issue


def is_restricted_guest(user_id, project_id, slug):
    """A "restricted guest" holds the GUEST role on a project that has not
    enabled `guest_view_all_features`, and may only see work items they
    created (mirrors `IssueViewSet.list`/`.retrieve` in app/views/issue)."""
    return ProjectMember.objects.filter(
        workspace__slug=slug,
        project_id=project_id,
        member_id=user_id,
        is_active=True,
        role=ROLE.GUEST.value,
        project__guest_view_all_features=False,
    ).exists()


def is_project_or_workspace_admin(user_id, project_id, slug):
    """An active project admin, or a workspace admin who is an active project
    member (the admin rule of the app's `allow_permission`)."""
    project_member = ProjectMember.objects.filter(
        workspace__slug=slug, project_id=project_id, member_id=user_id, is_active=True
    ).first()
    return project_member is not None and (
        project_member.role == ROLE.ADMIN.value
        or WorkspaceMember.objects.filter(
            workspace__slug=slug, member_id=user_id, role=ROLE.ADMIN.value, is_active=True
        ).exists()
    )


def visible_issue_q(user):
    """Issue filter for work items `user` may view, across projects: every
    issue in a project where they are an active member above GUEST or a GUEST
    with `guest_view_all_features`, otherwise only the issues they created."""
    return (
        Q(
            project__project_projectmember__member=user,
            project__project_projectmember__is_active=True,
            project__project_projectmember__role__gt=ROLE.GUEST.value,
        )
        | Q(
            project__project_projectmember__member=user,
            project__project_projectmember__is_active=True,
            project__project_projectmember__role=ROLE.GUEST.value,
            project__guest_view_all_features=True,
        )
        | Q(
            project__project_projectmember__member=user,
            project__project_projectmember__is_active=True,
            project__project_projectmember__role=ROLE.GUEST.value,
            project__guest_view_all_features=False,
            created_by=user,
        )
    )


def visible_relation_prefetches(user, expand=("issue_relation", "issue_related")):
    """Prefetches for the `issue_relation` / `issue_related` names in `expand`,
    keeping only relations whose other work item `user` may view."""
    visible_issue_ids = Issue.objects.filter(visible_issue_q(user)).values("id")
    querysets = {
        "issue_relation": IssueRelation.objects.filter(related_issue_id__in=visible_issue_ids).select_related(
            "related_issue__project", "related_issue__state"
        ),
        "issue_related": IssueRelation.objects.filter(issue_id__in=visible_issue_ids).select_related(
            "issue__project", "issue__state"
        ),
    }
    return [Prefetch(name, queryset=queryset) for name, queryset in querysets.items() if name in (expand or ())]
