# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import models
from django.db.models import Q

# Module imports
from .base import BaseModel


class WorkflowSetting(BaseModel):
    """A workflow automation value. A NULL ``workspace`` is the instance default; a row with one is an override."""

    workspace = models.ForeignKey(
        "db.Workspace",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="workflow_settings",
    )
    key = models.CharField(max_length=64)
    value = models.JSONField()

    class Meta:
        db_table = "workflow_settings"
        verbose_name = "Workflow Setting"
        verbose_name_plural = "Workflow Settings"
        constraints = [
            models.UniqueConstraint(fields=["workspace", "key"], name="workflow_setting_unique_per_workspace"),
            # NULL workspaces never collide in a plain unique constraint, so the instance default needs its own
            models.UniqueConstraint(
                fields=["key"],
                condition=Q(workspace__isnull=True),
                name="workflow_setting_unique_instance_default",
            ),
        ]

    def __str__(self):
        return f"{self.workspace_id or 'instance'}:{self.key}"
