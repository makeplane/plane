from django.conf import settings
from django.db import models
from django.utils import timezone
from django.db.models import Q

from plane.db.models.base import BaseModel


class Permission(BaseModel):
    """Global catalog of atomic capabilities that can be granted to roles."""

    key = models.CharField(max_length=120, unique=True)
    name = models.CharField(max_length=255)
    module = models.CharField(max_length=64, db_index=True)
    description = models.TextField(blank=True)

    class Meta:
        db_table = "rbac_permissions"
        ordering = ("module", "key")

    def __str__(self):
        return self.key


class PermissionGroup(BaseModel):
    """Workspace-defined reusable bundle of permissions."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="rbac_permission_groups")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    permissions = models.ManyToManyField(Permission, blank=True, related_name="permission_groups")
    is_template = models.BooleanField(default=True)

    class Meta:
        db_table = "rbac_permission_groups"
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "name"],
                condition=Q(deleted_at__isnull=True),
                name="rbac_permission_group_unique_name_workspace_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.name} <{self.workspace.slug}>"


class Role(BaseModel):
    """Workspace-defined role. Names, labels and permissions are not hardcoded."""

    BASE_ROLE_CHOICES = ((20, "Admin"), (15, "Member"), (5, "Guest"))

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="rbac_roles")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    color = models.CharField(max_length=32, default="#6B7280")
    # Compatibility level for built-in Taskika resources that still depend on the
    # legacy workspace/project role integer. Governance modules enforce the
    # granular permissions below independently.
    base_role = models.PositiveSmallIntegerField(choices=BASE_ROLE_CHOICES, default=15)
    is_default = models.BooleanField(default=False)
    # Grants access to Workspace Settings and organization administration.
    is_it_admin = models.BooleanField(default=False)
    permissions = models.ManyToManyField(Permission, blank=True, related_name="roles")
    permission_groups = models.ManyToManyField(PermissionGroup, blank=True, related_name="roles")

    class Meta:
        db_table = "rbac_roles"
        ordering = ("-is_default", "name")
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "name"],
                condition=Q(deleted_at__isnull=True),
                name="rbac_role_unique_name_workspace_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.name} <{self.workspace.slug}>"

    def effective_permission_keys(self):
        keys = {p.key for p in self.permissions.all()}
        for group in self.permission_groups.all():
            keys.update(p.key for p in group.permissions.all())
        return keys


class RoleAssignment(BaseModel):
    """Assigns a workspace role to a member."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="rbac_role_assignments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="rbac_role_assignments")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="assignments")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rbac_role_assignments_made",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "rbac_role_assignments"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "user"],
                condition=Q(deleted_at__isnull=True),
                name="rbac_role_assignment_unique_workspace_user_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.user_id}:{self.role_id}"


class TeamMembership(BaseModel):
    """Membership of a workspace member in a team with an optional team role."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="governance_team_memberships")
    team = models.ForeignKey("db.Team", on_delete=models.CASCADE, related_name="governance_memberships")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="governance_team_memberships")
    role = models.ForeignKey(Role, on_delete=models.SET_NULL, null=True, blank=True, related_name="team_memberships")
    is_lead = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "rbac_team_memberships"
        ordering = ("-is_lead", "-created_at")
        constraints = [
            models.UniqueConstraint(
                fields=["team", "member"],
                condition=Q(deleted_at__isnull=True),
                name="rbac_team_membership_unique_team_member_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.member_id} in {self.team_id}"


class MemberCredential(BaseModel):
    """Temporary credentials issued when an administrator creates a member account."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="rbac_member_credentials")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="rbac_member_credentials")
    role = models.ForeignKey(Role, on_delete=models.SET_NULL, null=True, blank=True, related_name="member_credentials")
    issued_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    must_change_password = models.BooleanField(default=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rbac_member_credentials"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "user"],
                condition=Q(deleted_at__isnull=True),
                name="rbac_member_credential_unique_workspace_user_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.user_id} @ {self.workspace_id}"


class WorkspaceCompanyType(BaseModel):
    """The company type template selected for a workspace."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="rbac_company_types")
    template_key = models.CharField(max_length=100)
    template_name = models.CharField(max_length=255)
    applied_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "rbac_workspace_company_types"
        ordering = ("-applied_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace"],
                condition=Q(deleted_at__isnull=True),
                name="rbac_workspace_company_type_unique_workspace_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.template_name} <{self.workspace.slug}>"
