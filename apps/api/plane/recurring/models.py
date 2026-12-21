from django.db import models
from django.db.models import Q

from plane.db.models.base import BaseModel


class Cadence(models.TextChoices):
    DAILY = "daily", "Daily"
    WEEKLY = "weekly", "Weekly"
    MONTHLY = "monthly", "Monthly"
    QUARTERLY = "quarterly", "Quarterly"
    YEARLY = "yearly", "Yearly"


class TodoTemplate(BaseModel):
    PRIORITY_CHOICES = (("low", "Low"), ("medium", "Medium"), ("high", "High"), ("urgent", "Urgent"))

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="recurring_todo_templates")
    project = models.ForeignKey(
        "db.Project", on_delete=models.SET_NULL, null=True, blank=True, related_name="recurring_todo_templates"
    )
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    cadence = models.CharField(max_length=20, choices=Cadence.choices)
    interval = models.PositiveSmallIntegerField(default=1)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    due_date_offset_days = models.IntegerField(default=0)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default="medium")
    is_active = models.BooleanField(default=True)
    last_generated_end = models.DateField(null=True, blank=True)

    assignees = models.ManyToManyField(
        "db.User", blank=True, related_name="recurring_todo_templates"
    )
    assignee_role = models.ForeignKey(
        "rbac.Role", on_delete=models.SET_NULL, null=True, blank=True, related_name="recurring_todo_templates"
    )
    assignee_team = models.ForeignKey(
        "db.Team", on_delete=models.SET_NULL, null=True, blank=True, related_name="recurring_todo_templates"
    )

    class Meta:
        db_table = "recurring_todo_templates"
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "name"],
                condition=Q(deleted_at__isnull=True),
                name="recurring_todo_template_unique_name_workspace_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.cadence})"


class TodoTemplateItem(BaseModel):
    template = models.ForeignKey(TodoTemplate, on_delete=models.CASCADE, related_name="items")
    title = models.CharField(max_length=500)
    description = models.TextField(blank=True)
    sort_order = models.FloatField(default=65535)
    is_required = models.BooleanField(default=True)

    class Meta:
        db_table = "recurring_todo_template_items"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return self.title


class TodoPeriod(BaseModel):
    STATUS_CHOICES = (("open", "Open"), ("completed", "Completed"), ("cancelled", "Cancelled"))

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="recurring_todo_periods")
    template = models.ForeignKey(
        TodoTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name="periods"
    )
    assignee = models.ForeignKey("db.User", on_delete=models.CASCADE, related_name="recurring_todo_periods")
    project = models.ForeignKey(
        "db.Project", on_delete=models.SET_NULL, null=True, blank=True, related_name="recurring_todo_periods"
    )
    name = models.CharField(max_length=255)
    cadence = models.CharField(max_length=20, choices=Cadence.choices)
    period_start = models.DateField()
    period_end = models.DateField()
    due_date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="open")
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "recurring_todo_periods"
        ordering = ("-period_start", "assignee_id")
        constraints = [
            models.UniqueConstraint(
                fields=["template", "assignee", "period_start"],
                condition=Q(deleted_at__isnull=True, template__isnull=False),
                name="recurring_todo_period_unique_template_assignee_period_when_deleted_at_null",
            )
        ]

    def __str__(self):
        return f"{self.name} {self.period_start} -> {self.assignee_id}"


class TodoItem(BaseModel):
    period = models.ForeignKey(TodoPeriod, on_delete=models.CASCADE, related_name="items")
    title = models.CharField(max_length=500)
    description = models.TextField(blank=True)
    sort_order = models.FloatField(default=65535)
    is_required = models.BooleanField(default=True)
    is_completed = models.BooleanField(default=False)
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        "db.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="completed_recurring_todo_items"
    )
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "recurring_todo_items"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return self.title
