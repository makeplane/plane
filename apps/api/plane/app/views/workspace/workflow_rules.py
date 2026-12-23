# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A workspace's side of the workflow engine: the rules that are on, and switching one off."""

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.views.base import BaseAPIView
from plane.billing.services.entitlements import WORKFLOW_ENGINE_FLAG_CODE, feature_gate_rejection
from plane.db.models import Workspace, WorkflowRule, WorkflowRuleOptOut

from .workflow_settings import WorkflowSettingsPermission

NOT_IN_PLAN_MESSAGE = "موتور گردش کار در پلن این ورک‌اسپیس فعال نیست."


def _item(rule, is_on: bool) -> dict:
    return {"id": str(rule.pk), "name": rule.name, "is_on": is_on}


class WorkspaceWorkflowRuleEndpoint(BaseAPIView):
    """Members read; admins switch."""

    permission_classes = [WorkflowSettingsPermission]

    def _refused(self, workspace):
        return feature_gate_rejection(workspace, WORKFLOW_ENGINE_FLAG_CODE, message=NOT_IN_PLAN_MESSAGE)

    def get(self, request, slug):
        workspace = Workspace.objects.get(slug=slug)
        refused = self._refused(workspace)
        if refused is not None:
            return Response(refused, status=status.HTTP_403_FORBIDDEN)
        off = set(WorkflowRuleOptOut.objects.filter(workspace=workspace).values_list("rule_id", flat=True))
        return Response([_item(rule, rule.pk not in off) for rule in WorkflowRule.objects.filter(is_enabled=True)])

    def patch(self, request, slug, pk):
        workspace = Workspace.objects.get(slug=slug)
        refused = self._refused(workspace)
        if refused is not None:
            return Response(refused, status=status.HTTP_403_FORBIDDEN)
        rule = WorkflowRule.objects.filter(pk=pk, is_enabled=True).first()
        if rule is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        is_on = request.data.get("is_on")
        if not isinstance(is_on, bool):
            return Response({"error": "is_on must be true or false"}, status=status.HTTP_400_BAD_REQUEST)
        if is_on:
            # removed for good: a soft deleted row would only pile up
            WorkflowRuleOptOut.all_objects.filter(rule=rule, workspace=workspace).delete()
        else:
            WorkflowRuleOptOut.objects.get_or_create(rule=rule, workspace=workspace)
        return Response(_item(rule, is_on))
