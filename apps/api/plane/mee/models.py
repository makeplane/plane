from django.db import models
from django.db.models import Q

from plane.db.models.base import BaseModel


class PeriodCadence(models.TextChoices):
    WEEKLY = "weekly", "Weekly"
    MONTHLY = "monthly", "Monthly"
    QUARTERLY = "quarterly", "Quarterly"
    YEARLY = "yearly", "Yearly"


class Unit(models.TextChoices):
    NUMBER = "number", "Number"
    PERCENT = "percent", "Percent"
    CURRENCY = "currency", "Currency"
    TEXT = "text", "Text"
    BOOLEAN = "boolean", "Boolean"


class Direction(models.TextChoices):
    HIGHER_BETTER = "higher_better", "Higher is better"
    LOWER_BETTER = "lower_better", "Lower is better"
    EXACT = "exact", "Exact match"


class Framework(BaseModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="mee_frameworks")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    objective = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "mee_frameworks"
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "name"],
                condition=Q(deleted_at__isnull=True),
                name="mee_framework_unique_name_workspace_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return self.name


class Indicator(BaseModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="mee_indicators")
    framework = models.ForeignKey(
        Framework, on_delete=models.SET_NULL, null=True, blank=True, related_name="indicators"
    )
    code = models.CharField(max_length=64)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    unit = models.CharField(max_length=20, choices=Unit.choices, default=Unit.NUMBER)
    direction = models.CharField(max_length=20, choices=Direction.choices, default=Direction.HIGHER_BETTER)
    category = models.CharField(max_length=120, blank=True)
    weight = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "mee_indicators"
        ordering = ("code", "name")
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "code"],
                condition=Q(deleted_at__isnull=True),
                name="mee_indicator_unique_code_workspace_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class MEPeriod(BaseModel):
    STATUS_CHOICES = (("upcoming", "Upcoming"), ("open", "Open"), ("closed", "Closed"))

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="mee_periods")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    cadence = models.CharField(max_length=20, choices=PeriodCadence.choices)
    start_date = models.DateField()
    end_date = models.DateField()
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="open")

    class Meta:
        db_table = "mee_periods"
        ordering = ("-start_date", "name")
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "name"],
                condition=Q(deleted_at__isnull=True),
                name="mee_period_unique_name_workspace_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.start_date} - {self.end_date})"


class IndicatorTarget(BaseModel):
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="mee_targets")
    indicator = models.ForeignKey(Indicator, on_delete=models.CASCADE, related_name="targets")
    period = models.ForeignKey(MEPeriod, on_delete=models.CASCADE, related_name="targets")
    target_value = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    target_text = models.CharField(max_length=255, blank=True)
    weight = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    notes = models.TextField(blank=True)

    assignees = models.ManyToManyField("db.User", blank=True, related_name="mee_targets")
    assignee_role = models.ForeignKey(
        "rbac.Role", on_delete=models.SET_NULL, null=True, blank=True, related_name="mee_targets"
    )
    assignee_team = models.ForeignKey(
        "db.Team", on_delete=models.SET_NULL, null=True, blank=True, related_name="mee_targets"
    )

    class Meta:
        db_table = "mee_targets"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["indicator", "period"],
                condition=Q(deleted_at__isnull=True),
                name="mee_target_unique_indicator_period_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.indicator.code} @ {self.period.name}"


class Evaluation(BaseModel):
    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("submitted", "Submitted"),
        ("approved", "Approved"),
        ("rejected", "Rejected"),
    )

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="mee_evaluations")
    target = models.ForeignKey(IndicatorTarget, on_delete=models.CASCADE, related_name="evaluations")
    indicator = models.ForeignKey(Indicator, on_delete=models.CASCADE, related_name="evaluations")
    period = models.ForeignKey(MEPeriod, on_delete=models.CASCADE, related_name="evaluations")
    responsible = models.ForeignKey("db.User", on_delete=models.CASCADE, related_name="mee_evaluations")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    actual_value = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    actual_text = models.CharField(max_length=255, blank=True)
    achievement_percent = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    weighted_score = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True)
    evidence_url = models.URLField(max_length=500, blank=True)
    submitted_by = models.ForeignKey(
        "db.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="mee_evaluations_submitted"
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        "db.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="mee_evaluations_reviewed"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True)

    class Meta:
        db_table = "mee_evaluations"
        ordering = ("period__start_date", "indicator__code")
        constraints = [
            models.UniqueConstraint(
                fields=["target", "responsible"],
                condition=Q(deleted_at__isnull=True),
                name="mee_evaluation_unique_target_responsible_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.indicator.code} - {self.responsible_id} - {self.period.name}"
