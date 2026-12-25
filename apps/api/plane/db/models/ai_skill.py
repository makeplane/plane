# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Skills the assistant can be given, and the instructions a workspace puts above everyone's chats."""

# Python imports
import uuid

# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q


class AISkill(models.Model):
    class Scope(models.TextChoices):
        SYSTEM = "system"  # ships with the product; read only
        INSTANCE = "instance"  # added by the instance admin, for every workspace
        WORKSPACE = "workspace"  # added by a workspace's managers
        USER = "user"  # one member's own, seen by nobody else

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scope = models.CharField(max_length=10, choices=Scope.choices)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, null=True, related_name="+")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, related_name="+")
    name = models.CharField(max_length=64)
    description = models.CharField(max_length=500, blank=True, default="")
    body = models.TextField()
    # further text files the body refers to: {path: content}
    files = models.JSONField(default=dict, blank=True)
    enabled = models.BooleanField(default=True)
    # workspace skills only: who gets it, and whether they can leave it out
    forced = models.BooleanField(default=False)
    everyone = models.BooleanField(default=True)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ai_skills"
        ordering = ("scope", "name")
        constraints = [
            models.UniqueConstraint(
                fields=["name"], condition=Q(scope__in=["system", "instance"]), name="ai_skill_global_uniq"
            ),
            models.UniqueConstraint(
                fields=["workspace", "name"], condition=Q(scope="workspace"), name="ai_skill_workspace_uniq"
            ),
            models.UniqueConstraint(
                fields=["workspace", "owner", "name"], condition=Q(scope="user"), name="ai_skill_user_uniq"
            ),
        ]


class AIInstruction(models.Model):
    """What a workspace's managers tell every assistant: for the workspace, or for one of its projects."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, null=True, related_name="+")
    text = models.TextField()
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ai_instructions"
        constraints = [
            models.UniqueConstraint(
                fields=["workspace"], condition=Q(project__isnull=True), name="ai_instruction_workspace_uniq"
            ),
            models.UniqueConstraint(
                fields=["workspace", "project"], condition=Q(project__isnull=False), name="ai_instruction_project_uniq"
            ),
        ]
