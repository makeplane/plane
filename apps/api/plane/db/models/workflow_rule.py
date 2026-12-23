# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import models
from django.db.models import Q

# Module imports
from .base import BaseModel


class WorkflowRule(BaseModel):
    """One automation of the instance: a trigger, its conditions and its actions.

    The shapes of the JSON fields are checked by ``plane.utils.workflow_rules.catalog``.
    ``code`` is set on the rules that ship with the product.
    """

    name = models.CharField(max_length=255)
    code = models.CharField(max_length=64, null=True, blank=True)
    is_enabled = models.BooleanField(default=False)
    # when the rule was last switched on or retimed: it does not reach back past this
    enabled_at = models.DateTimeField(null=True, blank=True)
    trigger = models.CharField(max_length=64)
    trigger_config = models.JSONField(default=dict)
    conditions = models.JSONField(default=list, blank=True)
    actions = models.JSONField(default=list)

    class Meta:
        db_table = "workflow_rules"
        verbose_name = "Workflow Rule"
        verbose_name_plural = "Workflow Rules"
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["code"], condition=Q(deleted_at__isnull=True), name="workflow_rule_unique_code"
            )
        ]

    def __str__(self):
        return self.name


class WorkflowRuleOptOut(BaseModel):
    """A workspace that switched one rule off for itself."""

    rule = models.ForeignKey(WorkflowRule, on_delete=models.CASCADE, related_name="opt_outs")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="workflow_rule_opt_outs")

    class Meta:
        db_table = "workflow_rule_opt_outs"
        verbose_name = "Workflow Rule Opt Out"
        verbose_name_plural = "Workflow Rule Opt Outs"
        constraints = [
            models.UniqueConstraint(
                fields=["rule", "workspace"],
                condition=Q(deleted_at__isnull=True),
                name="workflow_rule_opt_out_unique",
            )
        ]

    def __str__(self):
        return f"{self.rule_id}:{self.workspace_id}"


class WorkflowRun(BaseModel):
    """One time a rule acted on one work item. The unique key is what stops it acting twice."""

    STATUS_PENDING = "pending"
    STATUS_SUCCESS = "success"
    STATUS_FAILED = "failed"
    STATUS_SKIPPED = "skipped"
    STATUS_CHOICES = (
        (STATUS_PENDING, "Pending"),
        (STATUS_SUCCESS, "Success"),
        (STATUS_FAILED, "Failed"),
        (STATUS_SKIPPED, "Skipped"),
    )

    rule = models.ForeignKey(WorkflowRule, on_delete=models.CASCADE, related_name="runs")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="workflow_runs")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="workflow_runs")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="workflow_runs")
    # what makes this occasion distinct: the due date that was missed, or the state change
    dedupe_key = models.CharField(max_length=100)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    detail = models.TextField(blank=True, default="")

    class Meta:
        db_table = "workflow_runs"
        verbose_name = "Workflow Run"
        verbose_name_plural = "Workflow Runs"
        ordering = ("-created_at",)
        constraints = [models.UniqueConstraint(fields=["rule", "issue", "dedupe_key"], name="workflow_run_once")]
        indexes = [models.Index(fields=["-created_at"], name="workflow_run_created_idx")]

    def __str__(self):
        return f"{self.rule_id}:{self.issue_id}:{self.status}"
