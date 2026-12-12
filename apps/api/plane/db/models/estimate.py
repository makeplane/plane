# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

# Module imports
from .currency import EstimateCurrency
from .project import ProjectBaseModel


class EstimateType(models.TextChoices):
    CATEGORIES = "categories", "Categories"
    POINTS = "points", "Points"
    TIME = "time", "Time"
    COST = "cost", "Cost"


class EstimateTimeUnit(models.TextChoices):
    HOUR = "hour", "Hour"
    DAY = "day", "Day"
    WEEK = "week", "Week"
    MONTH = "month", "Month"


class Estimate(ProjectBaseModel):
    name = models.CharField(max_length=255)
    description = models.TextField(verbose_name="Estimate Description", blank=True)
    type = models.CharField(max_length=255, choices=EstimateType.choices, default=EstimateType.CATEGORIES)
    # only cost estimates carry a currency
    currency = models.CharField(max_length=3, choices=EstimateCurrency.choices, blank=True, default="")
    # only time estimates carry a unit, their point values are counted in it
    time_unit = models.CharField(max_length=5, choices=EstimateTimeUnit.choices, blank=True, default="")
    last_used = models.BooleanField(default=False)

    def __str__(self):
        """Return name of the estimate"""
        return f"{self.name} <{self.project.name}>"

    class Meta:
        unique_together = ["name", "project", "deleted_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "project"],
                condition=Q(deleted_at__isnull=True),
                name="estimate_unique_name_project_when_deleted_at_null",
            ),
            # a project uses at most one estimate of each type at a time
            models.UniqueConstraint(
                fields=["project", "type"],
                condition=Q(deleted_at__isnull=True, last_used=True),
                name="estimate_unique_active_type_per_project",
            ),
        ]
        verbose_name = "Estimate"
        verbose_name_plural = "Estimates"
        db_table = "estimates"
        ordering = ("name",)


class EstimatePoint(ProjectBaseModel):
    estimate = models.ForeignKey("db.Estimate", on_delete=models.CASCADE, related_name="points")
    key = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    description = models.TextField(blank=True)
    value = models.CharField(max_length=255)

    def __str__(self):
        """Return name of the estimate"""
        return f"{self.estimate.name} <{self.key}> <{self.value}>"

    class Meta:
        verbose_name = "Estimate Point"
        verbose_name_plural = "Estimate Points"
        db_table = "estimate_points"
        ordering = ("value",)


class IssueEstimateValue(ProjectBaseModel):
    """A work item's value in an estimate other than the project's primary one.

    The primary estimate (``Project.estimate``) keeps its value on ``Issue.estimate_point``,
    which charts, filters and grouping read.
    """

    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="estimate_values")
    estimate = models.ForeignKey("db.Estimate", on_delete=models.CASCADE, related_name="issue_values")
    estimate_point = models.ForeignKey("db.EstimatePoint", on_delete=models.CASCADE, related_name="issue_values")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["issue", "estimate"],
                condition=Q(deleted_at__isnull=True),
                name="issue_estimate_value_unique_when_deleted_at_null",
            )
        ]
        verbose_name = "Issue Estimate Value"
        verbose_name_plural = "Issue Estimate Values"
        db_table = "issue_estimate_values"
        ordering = ("-created_at",)


class IssueSpendValue(ProjectBaseModel):
    """What a work item actually used, measured in one of the project's estimate systems.

    Points and categories are picked from the estimate's own scale (``estimate_point``);
    time and cost are typed in freely (``amount``, counted in the estimate's unit or currency).
    """

    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="spend_values")
    estimate = models.ForeignKey("db.Estimate", on_delete=models.CASCADE, related_name="spend_values")
    estimate_point = models.ForeignKey(
        "db.EstimatePoint", on_delete=models.CASCADE, related_name="spend_values", null=True, blank=True
    )
    amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["issue", "estimate"],
                condition=Q(deleted_at__isnull=True),
                name="issue_spend_value_unique_when_deleted_at_null",
            )
        ]
        verbose_name = "Issue Spend Value"
        verbose_name_plural = "Issue Spend Values"
        db_table = "issue_spend_values"
        ordering = ("-created_at",)
