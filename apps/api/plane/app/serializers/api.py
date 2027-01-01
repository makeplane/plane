# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from .base import BaseSerializer
from .user import UserAdminLiteSerializer
from plane.db.models import APIToken, APIActivityLog, APITokenRevocation, APITokenWorkspaceAccess
from rest_framework import serializers
from django.utils import timezone


class APITokenSerializer(BaseSerializer):
    class Meta:
        model = APIToken
        fields = "__all__"
        read_only_fields = [
            "token",
            "expired_at",
            "created_at",
            "updated_at",
            "workspace",
            "user",
            "is_active",
            "last_used",
            "user_type",
        ]


class APITokenReadSerializer(BaseSerializer):
    is_active = serializers.SerializerMethodField()

    class Meta:
        model = APIToken
        exclude = ("token",)

    def get_is_active(self, obj: APIToken) -> bool:
        if not obj.is_active:
            return False
        if obj.expired_at is None:
            return True
        return timezone.now() < obj.expired_at


class APITokenAdminSerializer(BaseSerializer):
    """What an admin may know about someone else's token. Never includes the token itself."""

    owner = UserAdminLiteSerializer(source="user", read_only=True)
    is_revoked = serializers.SerializerMethodField()

    class Meta:
        model = APIToken
        fields = ["id", "label", "owner", "created_at", "expired_at", "last_used", "is_revoked"]
        read_only_fields = fields

    def get_is_revoked(self, obj: APIToken) -> bool:
        return not obj.is_active


class WorkspaceAPITokenSerializer(BaseSerializer):
    """The same fields for a token used in a workspace, with its use and state in that workspace."""

    id = serializers.UUIDField(source="token_id", read_only=True)
    label = serializers.CharField(source="token.label", read_only=True)
    owner = UserAdminLiteSerializer(source="token.user", read_only=True)
    created_at = serializers.DateTimeField(source="token.created_at", read_only=True)
    expired_at = serializers.DateTimeField(source="token.expired_at", read_only=True)
    is_revoked = serializers.SerializerMethodField()

    class Meta:
        model = APITokenWorkspaceAccess
        fields = ["id", "label", "owner", "created_at", "expired_at", "last_used", "is_revoked"]
        read_only_fields = fields

    def get_is_revoked(self, obj: APITokenWorkspaceAccess) -> bool:
        return not (obj.is_active and obj.token.is_active)


class APITokenRevocationSerializer(BaseSerializer):
    owner = UserAdminLiteSerializer(read_only=True)
    revoked_by = UserAdminLiteSerializer(read_only=True)
    workspace_name = serializers.CharField(source="workspace.name", read_only=True, default=None)

    class Meta:
        model = APITokenRevocation
        fields = [
            "id",
            "token",
            "token_label",
            "owner",
            "workspace",
            "workspace_name",
            "revoked_by",
            "reason",
            "created_at",
        ]
        read_only_fields = fields


class APIActivityLogSerializer(BaseSerializer):
    class Meta:
        model = APIActivityLog
        fields = "__all__"
