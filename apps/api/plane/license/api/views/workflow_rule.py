# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The instance admin's side of the workflow engine: the rules, and what they did."""

# Python imports
import uuid

# Django imports
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.db.models import WorkflowRule, WorkflowRun
from plane.utils.workflow_rules.catalog import validate_rule

from .base import BaseAPIView

RUN_HISTORY_LIMIT = 100
RULE_FIELDS = ("name", "trigger", "trigger_config", "conditions", "actions")


def _rule(rule) -> dict:
    return {
        "id": str(rule.pk),
        "code": rule.code,
        "is_enabled": rule.is_enabled,
        "enabled_at": rule.enabled_at,
        **{field: getattr(rule, field) for field in RULE_FIELDS},
    }


def _run(run) -> dict:
    return {
        "id": str(run.pk),
        "rule": str(run.rule_id),
        "rule_name": run.rule.name,
        "workspace_slug": run.workspace.slug,
        "issue_identifier": f"{run.project.identifier}-{run.issue.sequence_id}",
        "issue_name": run.issue.name,
        "status": run.status,
        "detail": run.detail,
        "created_at": run.created_at,
    }


def _refused(message: str) -> Response:
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


def _switch(data, current: bool) -> bool:
    value = data.get("is_enabled", current)
    if not isinstance(value, bool):
        raise ValueError("is_enabled must be true or false")
    return value


class WorkflowRuleEndpoint(BaseAPIView):
    def get(self, request):
        return Response({"rules": [_rule(rule) for rule in WorkflowRule.objects.all()]})

    def post(self, request):
        try:
            cleaned = validate_rule(request.data)
            enabled = _switch(request.data, False)
        except ValueError as error:
            return _refused(str(error))
        rule = WorkflowRule.objects.create(
            **cleaned, is_enabled=enabled, enabled_at=timezone.now() if enabled else None
        )
        return Response(_rule(rule), status=status.HTTP_201_CREATED)


class WorkflowRuleDetailEndpoint(BaseAPIView):
    def patch(self, request, pk):
        rule = WorkflowRule.objects.filter(pk=pk).first()
        if rule is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        try:
            cleaned = validate_rule({field: request.data.get(field, getattr(rule, field)) for field in RULE_FIELDS})
            enabled = _switch(request.data, rule.is_enabled)
        except ValueError as error:
            return _refused(str(error))

        # the clock restarts when the rule is switched on or its timing changes, so it never reaches back
        restarts = enabled and (not rule.is_enabled or cleaned["trigger_config"] != rule.trigger_config)
        for field, value in cleaned.items():
            setattr(rule, field, value)
        rule.is_enabled = enabled
        if restarts:
            rule.enabled_at = timezone.now()
        rule.save()
        return Response(_rule(rule))

    def delete(self, request, pk):
        rule = WorkflowRule.objects.filter(pk=pk).first()
        if rule is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if rule.code:
            return _refused("a ready rule can be switched off but not deleted")
        rule.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WorkflowRunEndpoint(BaseAPIView):
    def get(self, request):
        runs = WorkflowRun.objects.select_related("rule", "workspace", "project", "issue").order_by("-created_at")
        rule = request.query_params.get("rule")
        if rule:
            try:
                runs = runs.filter(rule_id=uuid.UUID(rule))
            except ValueError:
                return _refused("rule must be a rule id")
        return Response({"runs": [_run(run) for run in runs[:RUN_HISTORY_LIMIT]]})
