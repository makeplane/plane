from functools import wraps

from rest_framework import status
from rest_framework.response import Response

from plane.db.models import Workspace, WorkspaceMember
from plane.rbac.bootstrap import ensure_workspace_rbac
from plane.rbac.catalog import ALL_PERMISSION_KEYS
from plane.rbac.models import Role, RoleAssignment


def get_workspace_for_slug(slug):
    return Workspace.objects.filter(slug=slug, deleted_at__isnull=True).first()


def role_permission_keys(role):
    keys = {p.key for p in role.permissions.all()}
    for group in role.permission_groups.all():
        keys.update(p.key for p in group.permissions.all())
    return keys


def get_user_permissions(user, workspace):
    """Effective permission keys for a user in a workspace."""
    if user is None or not getattr(user, "is_authenticated", False):
        return set()
    if workspace is None:
        return set()
    member = WorkspaceMember.objects.filter(
        workspace=workspace, member=user, is_active=True, deleted_at__isnull=True
    ).first()
    if member is None:
        return set()

    if workspace.owner_id == user.id:
        return set(ALL_PERMISSION_KEYS)

    assignment = (
        RoleAssignment.objects.filter(workspace=workspace, user=user, is_active=True)
        .select_related("role")
        .prefetch_related("role__permissions", "role__permission_groups__permissions")
        .first()
    )
    if assignment and assignment.role:
        return role_permission_keys(assignment.role)

    ensure_workspace_rbac(workspace)
    default_role = (
        Role.objects.filter(workspace=workspace, is_default=True, base_role=member.role)
        .prefetch_related("permissions", "permission_groups__permissions")
        .order_by("created_at")
        .first()
    )
    if default_role:
        return role_permission_keys(default_role)
    return set()


def has_permission(user, workspace, permission_key):
    return permission_key in get_user_permissions(user, workspace)


def require_permission(permission_key):
    """Decorator for APIView methods that enforces a granular workspace permission."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(instance, request, *args, **kwargs):
            workspace = getattr(request, "workspace", None) or get_workspace_for_slug(kwargs.get("slug"))
            if workspace is None:
                return Response({"error": "Workspace not found."}, status=status.HTTP_404_NOT_FOUND)
            if not has_permission(request.user, workspace, permission_key):
                return Response(
                    {"error": "You don't have the required permissions."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if permission_key in IT_ADMIN_ONLY_PERMISSIONS and not is_workspace_it_admin(request.user, workspace):
                return Response(
                    {"error": "Only IT administrators can access workspace settings."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            return view_func(instance, request, *args, **kwargs)

        return _wrapped_view

    return decorator


IT_ADMIN_ONLY_PERMISSIONS = {
    "rbac.view",
    "rbac.manage",
    "members.manage",
    "teams.manage",
    "workspace.manage",
}


def is_workspace_it_admin(user, workspace):
    """True for the workspace owner or a member whose role is flagged as IT admin."""
    if user is None or not getattr(user, "is_authenticated", False) or workspace is None:
        return False
    if workspace.owner_id == user.id:
        return True
    return RoleAssignment.objects.filter(
        workspace=workspace,
        user=user,
        is_active=True,
        deleted_at__isnull=True,
        role__is_it_admin=True,
        role__deleted_at__isnull=True,
    ).exists()


def require_it_admin():
    """Decorator restricting an APIView method to workspace IT administrators."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(instance, request, *args, **kwargs):
            workspace = getattr(request, "workspace", None) or get_workspace_for_slug(kwargs.get("slug"))
            if workspace is None:
                return Response({"error": "Workspace not found."}, status=status.HTTP_404_NOT_FOUND)
            if not is_workspace_it_admin(request.user, workspace):
                return Response(
                    {"error": "You don't have the required permissions."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            return view_func(instance, request, *args, **kwargs)

        return _wrapped_view

    return decorator
