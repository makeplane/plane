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


class SalesPolicy(models.TextChoices):
    STRICT = "strict"
    FACTOR = "factor"
    USAGE = "usage"
    OPEN = "open"
    STOPPED = "stopped"


class CongestionPolicy(models.TextChoices):
    FAIR = "fair"
    PRIORITY = "priority"
    REJECT = "reject"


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

    # selling: when a new purchase is refused
    plan_policy = models.CharField(max_length=8, choices=SalesPolicy.choices, default=SalesPolicy.FACTOR)
    pack_policy = models.CharField(max_length=8, choices=SalesPolicy.choices, default=SalesPolicy.FACTOR)
    sales_factor = models.DecimalField(max_digits=5, decimal_places=2, default=2)
    usage_days = models.PositiveSmallIntegerField(default=14)
    usage_percent = models.PositiveSmallIntegerField(default=70)
    alert_percent = models.PositiveSmallIntegerField(default=80)
    # running: which queued job a free worker takes. 0 means a workspace has no cap of its own
    congestion_policy = models.CharField(max_length=8, choices=CongestionPolicy.choices, default=CongestionPolicy.FAIR)
    workspace_concurrency = models.PositiveSmallIntegerField(default=4)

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

    class Funding(models.TextChoices):
        PLAN = "plan"
        PACK = "pack"  # the workspace's windows do not count it
        PACK_5H = "pack_5h"  # only the workspace's five hour window does

    id = models.BigAutoField(primary_key=True)
    funding = models.CharField(max_length=8, choices=Funding.choices, default=Funding.PLAN)
    member_counted = models.BooleanField(default=True)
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


class PackConsume(models.TextChoices):
    AFTER_PLAN = "after_plan"
    BEFORE_PLAN = "before_plan"
    BUYER = "buyer"


class PackStart(models.TextChoices):
    PURCHASE = "purchase"
    FIRST_USE = "first_use"


class PackWindows(models.TextChoices):
    FREE = "free"
    ONLY_5H = "only_5h"


class AITokenPack(BaseModel):
    """Extra tokens on sale. ``plans`` empty means any plan may buy it."""

    name = models.CharField(max_length=80)
    tokens = models.PositiveBigIntegerField()
    price_toman = models.PositiveBigIntegerField()
    plans = models.ManyToManyField("billing.Plan", blank=True, related_name="+")
    monthly_limit = models.PositiveSmallIntegerField(null=True, blank=True)
    sort_order = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    consume = models.CharField(max_length=12, choices=PackConsume.choices, default=PackConsume.AFTER_PLAN)
    starts = models.CharField(max_length=10, choices=PackStart.choices, default=PackStart.PURCHASE)
    valid_days = models.PositiveIntegerField(null=True, blank=True, default=30)
    windows = models.CharField(max_length=8, choices=PackWindows.choices, default=PackWindows.FREE)
    member_cap_applies = models.BooleanField(default=True)

    class Meta:
        db_table = "ai_token_packs"
        ordering = ("sort_order", "price_toman")


class AIPackPurchase(BaseModel):
    """A bought pack. Its terms are those of the moment it was bought."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="ai_packs")
    pack = models.ForeignKey(AITokenPack, on_delete=models.SET_NULL, null=True, related_name="purchases")
    bought_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    request_key = models.CharField(max_length=64)
    name = models.CharField(max_length=80)
    tokens = models.PositiveBigIntegerField()
    remaining = models.PositiveBigIntegerField()
    price_toman = models.PositiveBigIntegerField()
    before_plan = models.BooleanField(default=False)
    buyer_chooses = models.BooleanField(default=False)
    valid_days = models.PositiveIntegerField(null=True, blank=True)
    # empty until the first use of a pack that starts then, and for one that never ends
    expires_at = models.DateTimeField(null=True, blank=True)
    windows = models.CharField(max_length=8, choices=PackWindows.choices, default=PackWindows.FREE)
    member_cap_applies = models.BooleanField(default=True)

    class Meta:
        db_table = "ai_pack_purchases"
        constraints = [models.UniqueConstraint(fields=["workspace", "request_key"], name="ai_pack_request_unique")]


class AIPackDraw(models.Model):
    """What one call took from one bought pack."""

    id = models.BigAutoField(primary_key=True)
    usage = models.ForeignKey(AIUsage, on_delete=models.CASCADE, related_name="draws")
    purchase = models.ForeignKey(AIPackPurchase, on_delete=models.CASCADE, related_name="draws")
    amount = models.PositiveBigIntegerField()

    class Meta:
        db_table = "ai_pack_draws"
