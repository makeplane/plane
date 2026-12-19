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


def require_manager(user, project) -> None:
    """For actions every member had before the role existed: cancelling and estimating."""
    if manager_role_enabled(project.workspace) and project_role(user, project.pk) not in MANAGING_ROLES:
        raise ProjectManagerRequired()


def require_delete_rights(user, project, obj) -> None:
    """Managers and admins delete. Without the role in the plan, whoever created it may too."""
    role = project_role(user, project.pk)
    if manager_role_enabled(project.workspace):
        if role not in MANAGING_ROLES:
            raise ProjectManagerRequired()
    elif role != ROLE.ADMIN.value and obj.created_by_id != user.pk:
        raise PermissionDenied("Only admin or creator can delete this")


def require_project_admin(user, project_id) -> None:
    """For project wide actions members could reach before: archive, publish, estimate systems."""
    project = _project(project_id)
    if project is None or not manager_role_enabled(project.workspace):
        return
    if project_role(user, project.pk) != ROLE.ADMIN.value:
        raise PermissionDenied("Only a project admin can do this")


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
    "project_role",
    "require_creator_or_manager",
    "require_delete_rights",
    "require_manager",
    "require_project_admin",
]
