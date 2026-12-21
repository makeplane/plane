# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

"""Workspace workflow settings: the effective value of each automation, and the workspace's override."""

from rest_framework import status
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response

from plane.app.permissions import ROLE
from plane.app.views.base import BaseAPIView
from plane.billing.services.entitlements import feature_gate_rejection
from plane.db.models import Workspace, WorkspaceMember
from plane.utils.workflow_settings import (
    AUTOMATIONS,
    effective_setting,
    set_workspace_override,
    setting_source,
)

WORKFLOW_SETTINGS_FLAG_CODE = "workflow_settings"
WORKFLOW_SETTINGS_NOT_IN_PLAN_MESSAGE = "تنظیمات workflow در پلن این ورک‌اسپیس فعال نیست."


class WorkflowSettingsPermission(BasePermission):
    """Members may read; only admins may change a value."""

    def has_permission(self, request, view):
        if request.user.is_anonymous:
            return False
        roles = [ROLE.ADMIN.value] if request.method not in SAFE_METHODS else [ROLE.ADMIN.value, ROLE.MEMBER.value]
        return WorkspaceMember.objects.filter(
            member=request.user,
            workspace__slug=view.kwargs.get("slug"),
            role__in=roles,
            is_active=True,
        ).exists()


def _item(workspace, key):
    return {
        "key": key,
        "configurable": AUTOMATIONS[key].configurable,
        "value": effective_setting(workspace, key),
        "source": setting_source(workspace, key),
    }


class WorkflowSettingsEndpoint(BaseAPIView):
    permission_classes = [WorkflowSettingsPermission]

    def _refused(self, workspace):
        return feature_gate_rejection(
            workspace, WORKFLOW_SETTINGS_FLAG_CODE, message=WORKFLOW_SETTINGS_NOT_IN_PLAN_MESSAGE
        )

    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        refused = self._refused(workspace)
        if refused is not None:
            return Response(refused, status=status.HTTP_403_FORBIDDEN)
        return Response([_item(workspace, key) for key in AUTOMATIONS], status=status.HTTP_200_OK)

    def patch(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        refused = self._refused(workspace)
        if refused is not None:
            return Response(refused, status=status.HTTP_403_FORBIDDEN)

        key = request.data.get("key")
        if key not in AUTOMATIONS:
            return Response({"error": "unknown workflow setting"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            set_workspace_override(workspace, key, request.data.get("value"), request.user)
        except ValueError as error:
            return Response({"error": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(_item(workspace, key), status=status.HTTP_200_OK)
