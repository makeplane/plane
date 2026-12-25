# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The AI services the instance admin connects, and their models."""

# Django imports
from django.conf import settings
from django.contrib.postgres.functions import RandomUUID
from django.db import models

# Module imports
from .domain_event import DatabaseNow


class AIProvider(models.Model):
    """An OpenAI-compatible service. The hub reads this table to hand the key to a worker."""

    id = models.UUIDField(primary_key=True, db_default=RandomUUID(), editable=False)
    name = models.CharField(max_length=80)
    base_url = models.CharField(max_length=500)
    # encrypted with plane.license.utils.encryption; never sent back to a client
    api_key = models.TextField(blank=True, default="", db_default="")
    enabled = models.BooleanField(default=True, db_default=True)
    # the admin's say-so that base_url may point inside the network, e.g. a model on the same server
    allow_internal = models.BooleanField(default=False, db_default=False)
    max_concurrency = models.SmallIntegerField(default=8, db_default=8)
    requests_per_minute = models.IntegerField(default=0, db_default=0)  # 0 is no limit
    created_at = models.DateTimeField(db_default=DatabaseNow(), editable=False)

    class Meta:
        db_table = "ai_providers"
        ordering = ("created_at",)

    def __str__(self):
        return self.name


class AIModel(models.Model):
    id = models.UUIDField(primary_key=True, db_default=RandomUUID(), editable=False)
    provider = models.ForeignKey(AIProvider, on_delete=models.CASCADE, related_name="models")
    model_id = models.CharField(max_length=120)
    # the name people see; the id is the service's own
    label = models.CharField(max_length=80, blank=True, default="", db_default="")
    context_length = models.IntegerField(default=64000, db_default=64000)
    max_output = models.IntegerField(default=4096, db_default=4096)
    supports_tools = models.BooleanField(default=True, db_default=True)
    # what it takes besides text
    supports_vision = models.BooleanField(default=False, db_default=False)
    supports_video = models.BooleanField(default=False, db_default=False)
    supports_documents = models.BooleanField(default=False, db_default=False)
    enabled = models.BooleanField(default=True, db_default=True)
    # its place in the fallback order of each role; empty means not used for it
    default_rank = models.SmallIntegerField(null=True, blank=True)
    small_rank = models.SmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(db_default=DatabaseNow(), editable=False)

    class Meta:
        db_table = "ai_models"
        ordering = ("created_at",)

    def __str__(self):
        return self.model_id


class AIModelBlock(models.Model):
    """A model switched off in a workspace: for everyone in it, or for one member."""

    id = models.BigAutoField(primary_key=True)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, related_name="+")
    model = models.ForeignKey(AIModel, on_delete=models.CASCADE, related_name="blocks")
    created_at = models.DateTimeField(db_default=DatabaseNow(), editable=False)

    class Meta:
        db_table = "ai_model_blocks"
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "model"], condition=models.Q(user__isnull=True), name="ai_block_workspace_uniq"
            ),
            models.UniqueConstraint(
                fields=["workspace", "model", "user"],
                condition=models.Q(user__isnull=False),
                name="ai_block_member_uniq",
            ),
        ]
