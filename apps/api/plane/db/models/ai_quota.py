# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Token quota: the settings, the limits set by hand, and the ledger.

The ledger is the record of what was used. The counters in Valkey are derived from it."""

# Django imports
from django.conf import settings
from django.db import models

# Module imports
from .base import BaseModel


class AIQuotaSettings(BaseModel):
    """One row for the instance. An empty capacity means the instance itself has no cap yet."""

    capacity_5h = models.PositiveBigIntegerField(null=True, blank=True)
    capacity_daily = models.PositiveBigIntegerField(null=True, blank=True)
    capacity_weekly = models.PositiveBigIntegerField(null=True, blank=True)
    # what a workspace gets when neither its plan nor the instance admin says otherwise
    default_5h = models.PositiveBigIntegerField(default=200_000)
    default_daily = models.PositiveBigIntegerField(default=1_000_000)
    default_weekly = models.PositiveBigIntegerField(default=4_000_000)
    timezone = models.CharField(max_length=64, default="Asia/Tehran")
    # Python's weekday(): Monday is 0, so Saturday is 5
    week_start = models.PositiveSmallIntegerField(default=5)

    class Meta:
        db_table = "ai_quota_settings"


class AIWorkspaceQuota(BaseModel):
    """The instance admin's own figure for one workspace, over what its plan says."""

    workspace = models.OneToOneField("db.Workspace", on_delete=models.CASCADE, related_name="ai_quota")
    tokens_5h = models.PositiveBigIntegerField(null=True, blank=True)
    tokens_daily = models.PositiveBigIntegerField(null=True, blank=True)
    tokens_weekly = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        db_table = "ai_workspace_quotas"


class AIMemberQuota(BaseModel):
    """The workspace's cap on a member. A row without a member is the cap of everyone without their own."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="ai_member_quotas")
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    tokens_5h = models.PositiveBigIntegerField(null=True, blank=True)
    tokens_daily = models.PositiveBigIntegerField(null=True, blank=True)
    tokens_weekly = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        db_table = "ai_member_quotas"
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "member"],
                condition=models.Q(deleted_at__isnull=True),
                nulls_distinct=False,
                name="ai_member_quota_unique",
            )
        ]


class AIUsage(models.Model):
    """One call to a model. ``tokens`` is what counts against the quota: the reservation until the
    answer says what was really used, and still the reservation when that is never learned."""

    class State(models.TextChoices):
        RESERVED = "reserved"
        SETTLED = "settled"
        RELEASED = "released"

    id = models.BigAutoField(primary_key=True)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="ai_usage")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    model = models.ForeignKey("db.AIModel", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    state = models.CharField(max_length=16, choices=State.choices, default=State.RESERVED)
    tokens = models.PositiveBigIntegerField()
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "ai_usage"
        indexes = [
            models.Index(fields=["workspace", "created_at"], name="ai_usage_workspace_idx"),
            models.Index(fields=["workspace", "user", "created_at"], name="ai_usage_member_idx"),
            models.Index(fields=["created_at"], name="ai_usage_created_idx"),
        ]
