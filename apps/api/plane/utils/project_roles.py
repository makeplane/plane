# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Project roles, and what is reserved for a project manager or admin.

A manager does everything a member does, and may also delete, cancel and estimate work. The app API
and the external API both ask here, so the two cannot drift.
"""

# Third party imports
from crum import get_current_user
from rest_framework import status
from rest_framework.exceptions import APIException, PermissionDenied

# Module imports
from plane.billing.services.entitlements import project_manager_role_rejection
from plane.db.models import Project, ProjectMember, WorkspaceMember
from plane.db.models.project import ROLE
from plane.utils.access_policy import CAPABILITIES, Capability, effective_allowed, effective_map
from plane.utils.error_codes import ERROR_CODES

# Everyone who may work in a project; guests only read and report.
PROJECT_CONTRIBUTOR_ROLES = (ROLE.ADMIN.value, ROLE.MANAGER.value, ROLE.MEMBER.value)
MANAGING_ROLES = (ROLE.ADMIN.value, ROLE.MANAGER.value)

CANCELLED = "cancelled"


class ProjectManagerRequired(APIException):
    status_code = status.HTTP_403_FORBIDDEN

    def __init__(self):
        # set directly, so the error code reaches the client as a number
        self.detail = {
            "error_code": ERROR_CODES["PROJECT_MANAGER_REQUIRED"],
            "error_message": "PROJECT_MANAGER_REQUIRED",
            "error": "Only a project manager or admin can do this.",
        }


def manager_role_enabled(workspace) -> bool:
    return project_manager_role_rejection(workspace) is None


def default_manager_refusal(workspace, role, requesting_role):
    """Why "manager by default" cannot be stored, as (body, status), or None when it can."""
    rejection = project_manager_role_rejection(workspace)
    if rejection is not None:
        return rejection, status.HTTP_403_FORBIDDEN
    if requesting_role != ROLE.ADMIN.value:
        return {"error": "Only a workspace admin can make someone a manager"}, status.HTTP_400_BAD_REQUEST
    if int(role) != ROLE.MEMBER.value:
        return {"error": "Only a workspace member can be a manager by default"}, status.HTTP_400_BAD_REQUEST
    return None


def is_role_choice(data):
    """Whether a request body changes a role and nothing else."""
    return "role" in data and set(data) <= {"role", "default_project_manager"}


def default_project_role(workspace_member):
    """The role a workspace member gets in a project nobody chose one for."""
    starts_as_manager = (
        workspace_member.default_project_manager
        and workspace_member.role == ROLE.MEMBER.value
        and manager_role_enabled(workspace_member.workspace)
    )
    return ROLE.MANAGER.value if starts_as_manager else workspace_member.role


def project_role(user, project_id):
    """The role the user acts with in the project, or None when they are not in it.

    A workspace admin who is a member of the project counts as its admin.
    """
    if user is None or not getattr(user, "is_authenticated", False) or not project_id:
        return None
    membership = (
        ProjectMember.objects.filter(member=user, project_id=project_id, is_active=True)
        .values_list("role", "workspace_id")
        .first()
    )
    if membership is None:
        return None
    role, workspace_id = membership
    is_workspace_admin = WorkspaceMember.objects.filter(
        member=user, workspace_id=workspace_id, role=ROLE.ADMIN.value, is_active=True
    ).exists()
    return ROLE.ADMIN.value if is_workspace_admin else role


def is_project_manager(user, project) -> bool:
    """Admin, or manager while the plan has the role. For powers that used to be the admin's alone."""
    role = project_role(user, project.pk)
    if role == ROLE.ADMIN.value:
        return True
    return role == ROLE.MANAGER.value and manager_role_enabled(project.workspace)


def _is_restricted_guest(user, project) -> bool:
    """A guest who sees only the work items they created (guest view-all is off)."""
    return (
        not project.guest_view_all_features
        and ProjectMember.objects.filter(project=project, member=user, role=ROLE.GUEST.value, is_active=True).exists()
    )


def has_project_capability(user, project, capability: str) -> bool:
    """Whether the user may do a configurable capability in the project (role-access-control design).

    False for a user who is not in the project. Admin is always allowed. A restricted guest is never
    granted a role-level capability: it could reach work items they cannot see. Their own-item
    rules are the only path, and they are checked where the item is known.
    """
    role = project_role(user, project.pk)
    if role is None:
        return False
    if (
        role == ROLE.GUEST.value
        and capability != Capability.INTAKE_WITHDRAW_OWN
        and _is_restricted_guest(user, project)
    ):
        return False
    return effective_allowed(project.workspace, capability, role, manager_role_enabled(project.workspace))


def project_capability_map(user, project) -> dict:
    """``has_project_capability`` for every configurable capability at once, for the web app."""
    role = project_role(user, project.pk)
    if role is None:
        return dict.fromkeys(CAPABILITIES, False)
    answers = effective_map(project.workspace, role, manager_role_enabled(project.workspace))
    if role == ROLE.GUEST.value and _is_restricted_guest(user, project):
        return {
            capability: allowed and capability == Capability.INTAKE_WITHDRAW_OWN
            for capability, allowed in answers.items()
        }
    return answers


def has_workspace_capability(user, workspace, capability: str) -> bool:
    """Whether the user may do a workspace-level configurable capability, from their workspace role."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    role = (
        WorkspaceMember.objects.filter(workspace=workspace, member=user, is_active=True)
        .values_list("role", flat=True)
        .first()
    )
    if role is None:
        return False
    return effective_allowed(workspace, capability, role, manager_enabled=False)


def require_manager(user, project, capability: str = Capability.WORK_ITEM_CANCEL_ESTIMATE) -> None:
    """For actions every member had before the role existed: cancelling and estimating.

    The rule applies only while the plan has the manager role; otherwise it is the previous behaviour.
    """
    if manager_role_enabled(project.workspace) and not has_project_capability(user, project, capability):
        raise ProjectManagerRequired()


def require_delete_rights(user, project, obj, capability: str = Capability.WORK_ITEM_DELETE) -> None:
    """Managers and admins delete. Without the role in the plan, whoever created it may too."""
    if manager_role_enabled(project.workspace):
        if not has_project_capability(user, project, capability):
            raise ProjectManagerRequired()
    elif project_role(user, project.pk) != ROLE.ADMIN.value and obj.created_by_id != user.pk:
        raise PermissionDenied("Only admin or creator can delete this")


def require_intake_withdraw_rights(user, project, obj) -> None:
    """Deciding an intake request is for managers. The creator may still withdraw their own, if allowed."""
    if has_project_capability(user, project, Capability.INTAKE_DECIDE):
        return
    if obj.created_by_id == user.pk and has_project_capability(user, project, Capability.INTAKE_WITHDRAW_OWN):
        return
    raise PermissionDenied("Only admin or creator can do this")


def require_project_admin(user, project_id) -> None:
    """For project wide actions members could reach before: archive, publish, estimate systems."""
    project = _project(project_id)
    if project is None or not manager_role_enabled(project.workspace):
        return
    if project_role(user, project.pk) != ROLE.ADMIN.value:
        raise PermissionDenied("Only a project admin can do this")


def require_estimate_admin(user, project_id) -> None:
    """Estimate systems are the admin's while the plan has the manager role, unless the matrix says more."""
    project = _project(project_id)
    if project is None or not manager_role_enabled(project.workspace):
        return
    if not has_project_capability(user, project, Capability.ESTIMATE_MANAGE):
        raise PermissionDenied("Only a project admin can do this")


def require_lower_roles(user, project, roles) -> None:
    """Someone managing members without being admin hands out and removes only roles below their own."""
    own = project_role(user, project.pk)
    if own == ROLE.ADMIN.value:
        return
    if own == ROLE.MANAGER.value and not manager_role_enabled(project.workspace):
        own = ROLE.MEMBER.value
    if own is None or any(role is None or int(role) >= own for role in roles):
        raise PermissionDenied("You can only manage members with a role below your own")


def require_creator_or_manager(user, project, obj) -> None:
    if obj.created_by_id != user.pk and not is_project_manager(user, project):
        raise PermissionDenied("Only admin or creator can do this")


def _project(project_id):
    return Project.objects.select_related("workspace").filter(pk=project_id).first()


def guard_work_item_changes(project_id, instance, attrs) -> None:
    """Refuse cancelling, restoring or estimating a work item to anyone but a manager or admin."""
    user = get_current_user()
    if user is None or user.is_anonymous:
        return

    state = attrs.get("state")
    current = instance.state if instance else None
    cancels = (
        state is not None
        and (current is None or state.pk != current.pk)
        and CANCELLED in (state.group, getattr(current, "group", None))
    )
    estimates = "estimate_point" in attrs and getattr(attrs["estimate_point"], "pk", None) != (
        instance.estimate_point_id if instance else None
    )
    if not (cancels or estimates):
        return

    project = _project(project_id)
    if project is not None:
        require_manager(user, project)


def guard_module_changes(project_id, instance, attrs) -> None:
    """Refuse cancelling or restoring a module to anyone but a manager or admin."""
    user = get_current_user()
    if user is None or user.is_anonymous:
        return

    new = attrs.get("status")
    old = instance.status if instance else None
    if new is None or new == old or CANCELLED not in (new, old):
        return

    project = _project(project_id)
    if project is not None:
        require_manager(user, project)


def guard_role_assignment(role, workspace) -> None:
    """The manager role cannot be handed out when the plan does not have it."""
    if role is not None and int(role) == ROLE.MANAGER.value and not manager_role_enabled(workspace):
        raise PermissionDenied("The project manager role is not included in your plan")


__all__ = [
    "CANCELLED",
    "MANAGING_ROLES",
    "PROJECT_CONTRIBUTOR_ROLES",
    "ProjectManagerRequired",
    "guard_module_changes",
    "guard_role_assignment",
    "guard_work_item_changes",
    "is_project_manager",
    "manager_role_enabled",
    "project_capability_map",
    "project_role",
    "require_creator_or_manager",
    "require_delete_rights",
    "require_estimate_admin",
    "require_lower_roles",
    "require_manager",
    "require_project_admin",
]
