# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q

# Module imports
from .base import BaseModel
from .workspace import Team


class WorkspaceRole(BaseModel):
    """A role defined in a workspace: a title and a description."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="workspace_roles")
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = "Workspace Role"
        verbose_name_plural = "Workspace Roles"
        db_table = "workspace_roles"
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "title"],
                condition=Q(deleted_at__isnull=True),
                name="workspace_role_unique_title_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.workspace.slug} - {self.title}"


class TeamMember(BaseModel):
    """A workspace member who belongs to a team (see ``Team``)."""

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="team_members")
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="team_memberships",
    )
    # The member's role in this team, picked from the workspace's roles. Optional.
    role = models.ForeignKey(
        WorkspaceRole,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="role_members",
    )

    class Meta:
        verbose_name = "Team Member"
        verbose_name_plural = "Team Members"
        db_table = "team_members"
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["team", "member"],
                condition=Q(deleted_at__isnull=True),
                name="team_member_unique_team_member_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.team.name} - {self.member_id}"
