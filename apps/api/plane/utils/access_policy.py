# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Configurable capabilities and their baseline per role.

The baseline is today's behaviour, so with no stored rows and the flag off nothing changes.
Stored rows and the effective rule are added in later steps of the role-access-control plan.
"""

from plane.billing.services.entitlements import ROLE_ACCESS_MATRIX_FLAG_CODE, has_feature
from plane.db.models import InstanceAccessPolicy, WorkspaceAccessPolicy
from plane.db.models.project import ROLE


class Capability:
    WORK_ITEM_DELETE = "work_item.delete"
    WORK_ITEM_CANCEL_ESTIMATE = "work_item.cancel_estimate"
    WORK_ITEM_RENAME = "work_item.rename"
    INTAKE_DECIDE = "intake.decide"
    INTAKE_WITHDRAW_OWN = "intake.withdraw_own"
    TIME_LOG_EDIT_OTHERS = "time_log.edit_others"
    PROJECT_CREATE = "project.create"
    WORKSPACE_INVITE = "workspace.invite"
    WORKSPACE_THEME_MANAGE = "workspace.theme.manage"
    PAGE_DELETE = "page.delete"
    CYCLE_DELETE = "cycle.delete"
    MODULE_DELETE = "module.delete"
    WORK_ITEM_ARCHIVE = "work_item.archive"
    PAGE_CREATE = "page.create"
    LABEL_MANAGE = "label.manage"
    STATE_MANAGE = "state.manage"
    ESTIMATE_MANAGE = "estimate.manage"
    PROJECT_MEMBERS_MANAGE = "project.members.manage"
    TEAM_MANAGE = "team.manage"
    DATA_EXPORT = "data.export"
    AI_QUOTA_MANAGE = "ai.quota.manage"


CAPABILITIES = (
    Capability.WORK_ITEM_DELETE,
    Capability.WORK_ITEM_CANCEL_ESTIMATE,
    Capability.WORK_ITEM_RENAME,
    Capability.INTAKE_DECIDE,
    Capability.INTAKE_WITHDRAW_OWN,
    Capability.TIME_LOG_EDIT_OTHERS,
    Capability.PROJECT_CREATE,
    Capability.WORKSPACE_INVITE,
    Capability.WORKSPACE_THEME_MANAGE,
    Capability.PAGE_DELETE,
    Capability.CYCLE_DELETE,
    Capability.MODULE_DELETE,
    Capability.WORK_ITEM_ARCHIVE,
    Capability.PAGE_CREATE,
    Capability.LABEL_MANAGE,
    Capability.STATE_MANAGE,
    Capability.ESTIMATE_MANAGE,
    Capability.PROJECT_MEMBERS_MANAGE,
    Capability.TEAM_MANAGE,
    Capability.DATA_EXPORT,
    Capability.AI_QUOTA_MANAGE,
)

_ADMIN = ROLE.ADMIN.value
_MANAGER = ROLE.MANAGER.value
_MEMBER = ROLE.MEMBER.value
_GUEST = ROLE.GUEST.value


def _row(admin: bool, manager: bool, member: bool, guest: bool) -> dict:
    return {_ADMIN: admin, _MANAGER: manager, _MEMBER: member, _GUEST: guest}


# Values are (admin, manager, member, guest), copied from the design doc baseline.
BASELINE = {
    Capability.WORK_ITEM_DELETE: _row(True, True, False, False),
    Capability.WORK_ITEM_CANCEL_ESTIMATE: _row(True, True, False, False),
    Capability.WORK_ITEM_RENAME: _row(True, True, False, False),
    Capability.INTAKE_DECIDE: _row(True, True, False, False),
    # Excess today (creator may delete own intake request); kept as baseline, owner decides.
    Capability.INTAKE_WITHDRAW_OWN: _row(True, True, True, True),
    Capability.TIME_LOG_EDIT_OTHERS: _row(True, True, False, False),
    # Excess today (member may create projects); kept as baseline, owner decides.
    Capability.PROJECT_CREATE: _row(True, True, True, False),
    # Excess today (member may invite, capped at own role); kept as baseline, owner decides.
    Capability.WORKSPACE_INVITE: _row(True, True, True, False),
    # Excess today (member may change workspace themes); kept as baseline, owner decides.
    Capability.WORKSPACE_THEME_MANAGE: _row(True, True, True, False),
    Capability.PAGE_DELETE: _row(True, False, False, False),
    Capability.CYCLE_DELETE: _row(True, True, False, False),
    Capability.MODULE_DELETE: _row(True, True, False, False),
    Capability.WORK_ITEM_ARCHIVE: _row(True, True, True, False),
    Capability.PAGE_CREATE: _row(True, True, True, False),
    Capability.LABEL_MANAGE: _row(True, False, False, False),
    Capability.STATE_MANAGE: _row(True, False, False, False),
    Capability.ESTIMATE_MANAGE: _row(True, False, False, False),
    Capability.PROJECT_MEMBERS_MANAGE: _row(True, False, False, False),
    Capability.TEAM_MANAGE: _row(True, False, False, False),
    Capability.DATA_EXPORT: _row(True, True, True, False),
    Capability.AI_QUOTA_MANAGE: _row(True, False, False, False),
}


def baseline_allowed(capability: str, role: int) -> bool:
    """Whether the role may do the capability under today's rules. Unknown capabilities are refused."""
    row = BASELINE.get(capability)
    if row is None:
        return False
    return bool(row.get(int(role), False))


def _effective_role(role: int, manager_enabled: bool) -> int:
    """A manager acts as a member while the plan lacks the manager role (manager spec)."""
    if int(role) == _MANAGER and not manager_enabled:
        return _MEMBER
    return int(role)


def effective_allowed(workspace, capability: str, role: int, manager_enabled: bool) -> bool:
    """Whether the role may do the capability in this workspace.

    - Admin is always allowed (the floor, so an instance cannot lock its admins out).
    - Flag off for the workspace: the baseline applies and stored rows are ignored.
    - Flag on: allowed = instance ceiling AND workspace restriction. A missing instance row is the
      baseline; a missing workspace row is no restriction. A workspace row can only narrow.

    Each call makes one flag check and up to two small queries. Callers that need many answers at
    once should use ``effective_map``.
    """
    role = _effective_role(role, manager_enabled)
    if role == _ADMIN:
        return True
    if not has_feature(workspace, ROLE_ACCESS_MATRIX_FLAG_CODE):
        return baseline_allowed(capability, role)

    instance = (
        InstanceAccessPolicy.objects.filter(capability=capability, role=role).values_list("allowed", flat=True).first()
    )
    instance_allowed = baseline_allowed(capability, role) if instance is None else bool(instance)
    if not instance_allowed:
        return False

    restriction = (
        WorkspaceAccessPolicy.objects.filter(workspace=workspace, capability=capability, role=role)
        .values_list("allowed", flat=True)
        .first()
    )
    return True if restriction is None else bool(restriction)


def effective_map(workspace, role: int, manager_enabled: bool) -> dict:
    """The effective answer for every configurable capability, for one role in one workspace."""
    return {
        capability: effective_allowed(workspace, capability, role, manager_enabled) for capability in CAPABILITIES
    }


ROLES = (_ADMIN, _MANAGER, _MEMBER, _GUEST)


def instance_ceiling(capability: str, role: int) -> bool:
    """The instance value for one role: the stored row, or the baseline when none is stored."""
    from plane.db.models import InstanceAccessPolicy

    policies = InstanceAccessPolicy.objects.filter(capability=capability, role=role)
    stored = policies.values_list("allowed", flat=True).first()
    if stored is None:
        return baseline_allowed(capability, role)
    return bool(stored)


def parse_rows(rows):
    """Validate ``[{"capability", "role", "allowed"}]``. Returns ``(parsed, error)``; error is None when valid."""
    if not isinstance(rows, list):
        return [], "rows must be a list"
    parsed = []
    for row in rows:
        if not isinstance(row, dict):
            return [], "each row must be an object"
        capability, role, allowed = row.get("capability"), row.get("role"), row.get("allowed")
        if capability not in CAPABILITIES:
            return [], f"unknown capability: {capability}"
        if isinstance(role, bool) or not isinstance(role, int) or role not in ROLES:
            return [], f"unknown role: {role}"
        if not isinstance(allowed, bool):
            return [], "allowed must be true or false"
        parsed.append((capability, role, allowed))
    return parsed, None


def role_access_matrix_enabled(workspace) -> bool:
    """Whether the workspace's plan includes the role access matrix. Off means the baseline applies."""
    return has_feature(workspace, ROLE_ACCESS_MATRIX_FLAG_CODE)
