# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

# Module imports
from .base import BaseModel
from .estimate import EstimateCurrency


class MemberHourlyRate(BaseModel):
    """What a member of a workspace is paid per hour in one currency, from a given day on.

    Each currency has its own history: the rate in force on a day is the row of that
    currency with the latest ``effective_from`` that is not after it. Rows hang off the
    user rather than the membership, so the history survives a member leaving and joining
    again.
    """

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="member_hourly_rates")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hourly_rates")
    # counted in whole units of the currency (rials, not millions of rials)
    amount = models.DecimalField(max_digits=18, decimal_places=2, validators=[MinValueValidator(0)])
    currency = models.CharField(max_length=3, choices=EstimateCurrency.choices)
    effective_from = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "member", "currency", "effective_from"],
                condition=Q(deleted_at__isnull=True),
                name="member_hourly_rate_unique_currency_day_when_not_deleted",
            )
        ]
        verbose_name = "Member Hourly Rate"
        verbose_name_plural = "Member Hourly Rates"
        db_table = "member_hourly_rates"
        ordering = ("-effective_from",)

    def __str__(self):
        return f"{self.member_id} <{self.workspace_id}> {self.amount} {self.currency} from {self.effective_from}"
