from django.db import transaction
from django.utils import timezone

from plane.db.models import WorkspaceMember
from plane.rbac.catalog import (
    COMPANY_TYPE_TEMPLATE_MAP,
    DEFAULT_PERMISSION_GROUPS,
    DEFAULT_ROLES,
    PERMISSION_DEFINITIONS,
    ROLE_TEMPLATE_NAME,
)
from plane.rbac.models import Permission, PermissionGroup, Role, RoleAssignment, WorkspaceCompanyType


def sync_permission_catalog():
    """Ensure every capability defined in code exists in the catalog table."""
    permissions = {}
    for definition in PERMISSION_DEFINITIONS:
        permission, _ = Permission.all_objects.update_or_create(
            key=definition["key"],
            defaults={
                "name": definition["name"],
                "module": definition["module"],
                "description": definition["description"],
                "deleted_at": None,
            },
        )
        permissions[permission.key] = permission
    return permissions


def assign_role(workspace, user, role, actor=None):
    """Assign a workspace role to a member and keep the legacy role in sync."""
    with transaction.atomic():
        member = WorkspaceMember.objects.filter(workspace=workspace, member=user, is_active=True).first()
        if member is None:
            raise ValueError("User is not an active member of this workspace.")

        assignment = RoleAssignment.objects.filter(workspace=workspace, user=user).select_for_update().first()
        if assignment is None:
            assignment = RoleAssignment.objects.create(
                workspace=workspace,
                user=user,
                role=role,
                assigned_by=actor,
            )
        else:
            assignment.role = role
            assignment.is_active = True
            assignment.assigned_by = actor
            assignment.save()

        if member.role != role.base_role:
            member.role = role.base_role
            member.save(update_fields=["role", "updated_at"])
        return assignment


def remove_role_assignment(workspace, user, actor=None):
    assignment = RoleAssignment.objects.filter(workspace=workspace, user=user).first()
    if assignment:
        RoleAssignment.objects.filter(pk=assignment.pk).update(deleted_at=timezone.now(), is_active=False)
    return assignment


@transaction.atomic
def apply_role_template(workspace, update_existing=True):
    """Create (or reset) the reusable organization role template for a workspace."""
    permissions = sync_permission_catalog()

    groups = {}
    for name, keys in DEFAULT_PERMISSION_GROUPS.items():
        group = PermissionGroup.objects.filter(workspace=workspace, name=name).first()
        if group is None:
            group = PermissionGroup.objects.create(workspace=workspace, name=name, is_template=True)
        elif update_existing:
            group.is_template = True
            group.save(update_fields=["is_template", "updated_at"])
        if group is None or update_existing or not group.permissions.exists():
            group.permissions.set([permissions[key] for key in keys if key in permissions])
        groups[name] = group

    roles = []
    for spec in DEFAULT_ROLES:
        role = Role.objects.filter(workspace=workspace, name=spec["name"]).first()
        if role is None:
            role = Role.objects.create(
                workspace=workspace,
                name=spec["name"],
                description=spec["description"],
                base_role=spec["base_role"],
                is_default=spec["is_default"],
                is_it_admin=spec.get("is_it_admin", False),
                color=spec.get("color", "#6B7280"),
            )
        elif update_existing:
            role.description = spec["description"]
            role.base_role = spec["base_role"]
            role.is_default = spec["is_default"]
            role.is_it_admin = spec.get("is_it_admin", False)
            role.color = spec.get("color", role.color)
            role.save(update_fields=["description", "base_role", "is_default", "is_it_admin", "color", "updated_at"])
        else:
            roles.append(role)
            continue

        role.permissions.set([permissions[key] for key in spec["permission_keys"] if key in permissions])
        role.permission_groups.set([groups[name] for name in spec["permission_groups"] if name in groups])
        roles.append(role)

    return roles


@transaction.atomic
def ensure_workspace_rbac(workspace):
    """Create starter permission groups, roles and owner assignment for a workspace."""
    sync_permission_catalog()

    existing_roles = list(Role.objects.filter(workspace=workspace))
    if not existing_roles:
        apply_role_template(workspace, update_existing=False)

    owner = workspace.owner
    if owner is not None and not RoleAssignment.objects.filter(workspace=workspace, user=owner).exists():
        admin_role = (
            Role.objects.filter(workspace=workspace, is_default=True, base_role=20).order_by("created_at").first()
        )
        if admin_role:
            member = WorkspaceMember.objects.filter(workspace=workspace, member=owner, is_active=True).first()
            RoleAssignment.objects.create(workspace=workspace, user=owner, role=admin_role)
            if member and member.role != admin_role.base_role:
                member.role = admin_role.base_role
                member.save(update_fields=["role", "updated_at"])

    return Role.objects.filter(workspace=workspace)


def seed_existing_workspaces():
    from plane.db.models import Workspace

    sync_permission_catalog()
    for workspace in Workspace.objects.all():
        ensure_workspace_rbac(workspace)


@transaction.atomic
def apply_company_template(workspace, template_key):
    """Apply a company-type template, replacing roles and permission groups.

    Existing member role assignments are preserved by matching role names, or by
    falling back to a template role with the same access level.
    """
    template = COMPANY_TYPE_TEMPLATE_MAP.get(template_key)
    if template is None:
        raise ValueError("Unknown company type.")

    permissions = sync_permission_catalog()
    now = timezone.now()

    existing_assignments = list(
        RoleAssignment.objects.filter(workspace=workspace, is_active=True).select_related("role")
    )

    # Replace existing roles and permission groups with the company template.
    Role.objects.filter(workspace=workspace).update(deleted_at=now)
    PermissionGroup.objects.filter(workspace=workspace).update(deleted_at=now, is_template=False)

    groups = {}
    for name, keys in template["groups"].items():
        group = PermissionGroup.objects.create(workspace=workspace, name=name, is_template=True)
        group.permissions.set([permissions[key] for key in keys if key in permissions])
        groups[name] = group

    roles = {}
    for spec in template["roles"]:
        role = Role.objects.create(
            workspace=workspace,
            name=spec["name"],
            description=spec["description"],
            base_role=spec["base_role"],
            is_default=spec["is_default"],
            is_it_admin=spec.get("is_it_admin", False),
            color=spec["color"],
        )
        role.permissions.set([permissions[key] for key in spec["permission_keys"] if key in permissions])
        role.permission_groups.set([groups[name] for name in spec["permission_groups"] if name in groups])
        roles[spec["name"]] = role

    default_by_base = {}
    for role in roles.values():
        if role.is_default and role.base_role not in default_by_base:
            default_by_base[role.base_role] = role
    fallback_role = (
        default_by_base.get(15)
        or next((r for r in roles.values() if r.base_role == 15), None)
        or next(iter(roles.values()))
    )

    # Re-point existing assignments to the new template roles.
    for assignment in existing_assignments:
        old_role = assignment.role
        new_role = roles.get(old_role.name) if old_role else None
        if new_role is None:
            new_role = default_by_base.get(old_role.base_role) if old_role else None
        if new_role is None:
            new_role = fallback_role
        assignment.role = new_role
        assignment.save(update_fields=["role", "updated_at"])
        WorkspaceMember.objects.filter(workspace=workspace, member_id=assignment.user_id, is_active=True).update(
            role=new_role.base_role
        )

    admin_role = (
        default_by_base.get(20)
        or next((r for r in roles.values() if r.base_role == 20), None)
        or fallback_role
    )
    owner = workspace.owner
    if owner is not None:
        member = WorkspaceMember.objects.filter(workspace=workspace, member=owner, is_active=True).first()
        if member is not None:
            assign_role(workspace, owner, admin_role, actor=owner)
        else:
            existing = RoleAssignment.objects.filter(workspace=workspace, user=owner).first()
            if existing:
                existing.role = admin_role
                existing.save(update_fields=["role", "updated_at"])
            else:
                RoleAssignment.objects.create(workspace=workspace, user=owner, role=admin_role)

    WorkspaceCompanyType.objects.filter(workspace=workspace).update(deleted_at=now)
    company_type = WorkspaceCompanyType.objects.create(
        workspace=workspace,
        template_key=template["key"],
        template_name=template["name"],
    )
    return {
        "company_type": company_type,
        "template": template,
        "roles": list(roles.values()),
        "groups": list(groups.values()),
    }
