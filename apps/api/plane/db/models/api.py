# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
from uuid import uuid4

# Django imports
from django.db import models
from django.conf import settings

from .base import BaseModel


def generate_label_token():
    return uuid4().hex


def generate_token():
    return "plane_api_" + uuid4().hex


class APIToken(BaseModel):
    # Meta information
    label = models.CharField(max_length=255, default=generate_label_token)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    last_used = models.DateTimeField(null=True)

    # Token
    token = models.CharField(max_length=255, unique=True, default=generate_token, db_index=True)

    # User Information
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bot_tokens")
    user_type = models.PositiveSmallIntegerField(choices=((0, "Human"), (1, "Bot")), default=0)
    workspace = models.ForeignKey("db.Workspace", related_name="api_tokens", on_delete=models.CASCADE, null=True)
    expired_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        verbose_name = "API Token"
        verbose_name_plural = "API Tokems"
        db_table = "api_tokens"
        ordering = ("-created_at",)

    def __str__(self):
        return str(self.user.id)


class APITokenWorkspaceAccess(BaseModel):
    """Use of a personal API token in one workspace.

    A token belongs to a user and works in every workspace they are a member of. A row is added the
    first time the token is used in a workspace, so workspace admins only see tokens that reached their
    workspace, and can block one there without breaking it in the owner's other workspaces.
    """

    token = models.ForeignKey("db.APIToken", on_delete=models.CASCADE, related_name="workspace_access")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="api_token_access")
    is_active = models.BooleanField(default=True)
    last_used = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["token", "workspace"],
                condition=models.Q(deleted_at__isnull=True),
                name="api_token_access_unique_token_workspace_when_deleted_at_null",
            )
        ]
        verbose_name = "API Token Workspace Access"
        verbose_name_plural = "API Token Workspace Access"
        db_table = "api_token_workspace_access"
        ordering = ("-created_at",)


class APITokenRevocation(BaseModel):
    """Record of an API token being revoked. The label and owner are kept after the token is deleted."""

    class Reason(models.TextChoices):
        ADMIN = "admin", "Revoked by an admin"
        MEMBER_REMOVED = "member_removed", "Member removed from the workspace"
        MEMBER_LEFT = "member_left", "Member left the workspace"
        ACCOUNT_DEACTIVATED = "account_deactivated", "Account deactivated"

    token = models.ForeignKey("db.APIToken", on_delete=models.SET_NULL, null=True, related_name="revocations")
    token_label = models.CharField(max_length=255)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="api_token_revocations"
    )
    # Null when the token was revoked everywhere
    workspace = models.ForeignKey(
        "db.Workspace", on_delete=models.CASCADE, null=True, related_name="api_token_revocations"
    )
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="revoked_api_tokens"
    )
    reason = models.CharField(max_length=30, choices=Reason.choices)

    class Meta:
        verbose_name = "API Token Revocation"
        verbose_name_plural = "API Token Revocations"
        db_table = "api_token_revocations"
        ordering = ("-created_at",)


class APIActivityLog(BaseModel):
    token_identifier = models.CharField(max_length=255)

    # Request Info
    path = models.CharField(max_length=255)
    method = models.CharField(max_length=10)
    query_params = models.TextField(null=True, blank=True)
    headers = models.TextField(null=True, blank=True)
    body = models.TextField(null=True, blank=True)

    # Response info
    response_code = models.PositiveIntegerField()
    response_body = models.TextField(null=True, blank=True)

    # Meta information
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, null=True, blank=True)

    class Meta:
        verbose_name = "API Activity Log"
        verbose_name_plural = "API Activity Logs"
        db_table = "api_activity_logs"
        ordering = ("-created_at",)

    def __str__(self):
        return str(self.token_identifier)
