# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The worker servers and their queue. The hub (apps/ai-hub) reads and writes these tables
with plain SQL, so every column it may leave out has a database default."""

# Django imports
from django.contrib.postgres.functions import RandomUUID
from django.db import models
from django.db.models import Q, Value

# Module imports
from .ai_provider import AIProvider
from .domain_event import DatabaseNow


class AIWorker(models.Model):
    class State(models.TextChoices):
        PENDING = "pending"  # added in the panel, not joined yet
        ACTIVE = "active"
        DRAINING = "draining"  # finishes what it has, takes nothing new
        DISABLED = "disabled"

    id = models.UUIDField(primary_key=True, db_default=RandomUUID(), editable=False)
    name = models.CharField(max_length=80)
    state = models.CharField(max_length=12, choices=State.choices, default=State.PENDING, db_default=State.PENDING)
    slots = models.SmallIntegerField(default=4, db_default=4)
    version = models.CharField(max_length=32, blank=True, default="", db_default="")
    protocol_version = models.SmallIntegerField(default=0, db_default=0)
    builtin = models.BooleanField(default=False, db_default=False)
    join_token_hash = models.CharField(max_length=64, null=True, blank=True, unique=True)
    join_expires_at = models.DateTimeField(null=True, blank=True)
    credential_hash = models.CharField(max_length=64, null=True, blank=True, unique=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=DatabaseNow(), editable=False)

    class Meta:
        db_table = "ai_workers"
        ordering = ("created_at",)

    def __str__(self):
        return self.name


class AIJob(models.Model):
    class State(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        DONE = "done"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, db_default=RandomUUID(), editable=False)
    kind = models.CharField(max_length=32)
    state = models.CharField(max_length=8, choices=State.choices, default=State.QUEUED, db_default=State.QUEUED)
    payload = models.JSONField(default=dict, db_default=Value({}, models.JSONField()))
    output = models.JSONField(null=True, blank=True)
    error = models.TextField(blank=True, default="", db_default="")
    # who runs it; the hub sets it
    worker = models.ForeignKey(AIWorker, null=True, blank=True, on_delete=models.SET_NULL, related_name="jobs")
    # set when only one particular server may take it
    target = models.ForeignKey(AIWorker, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    # a model call: the hub adds this provider's address and key when it hands the job out
    # who the call is for, and how it waits when the platform is busy
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    priority = models.PositiveSmallIntegerField(default=0, db_default=0)
    background = models.BooleanField(default=False, db_default=False)
    provider = models.ForeignKey(AIProvider, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    attempts = models.SmallIntegerField(default=0, db_default=0)
    created_at = models.DateTimeField(db_default=DatabaseNow(), editable=False)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ai_jobs"
        indexes = [
            models.Index(fields=["created_at"], condition=Q(state="queued"), name="ai_jobs_queued_idx"),
        ]

    def __str__(self):
        return f"{self.kind} {self.id}"
