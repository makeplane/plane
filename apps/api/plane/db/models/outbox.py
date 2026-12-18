# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import uuid

from django.db import models

from plane.db.mixins import TimeAuditModel


class TaskOutbox(TimeAuditModel):
    """Transactional outbox entry for reliable Celery task delivery.

    Inherits from TimeAuditModel (plain models.Model) rather than BaseModel /
    SoftDeleteModel so completed rows are permanently removed via SQL DELETE
    without triggering soft-delete background tasks.
    """

    id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False, db_index=True, primary_key=True)
    task_name = models.CharField(max_length=255)
    task_args = models.JSONField(default=list, blank=True)
    task_kwargs = models.JSONField(default=dict, blank=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = "Task Outbox"
        verbose_name_plural = "Task Outboxes"
        db_table = "task_outboxes"
        ordering = ("created_at",)
        indexes = [
            models.Index(fields=["dispatched_at", "created_at"], name="task_outbox_dispatch_idx"),
        ]

    def __str__(self):
        return f"{self.task_name} ({self.id})"
