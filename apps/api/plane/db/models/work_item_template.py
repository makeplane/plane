# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q

# Module imports
from .base import BaseModel

PRIORITY_CHOICES = (
    ("urgent", "Urgent"),
    ("high", "High"),
    ("medium", "Medium"),
    ("low", "Low"),
    ("none", "None"),
)


class WorkItemTemplate(BaseModel):
    """A standard sequence of tasks that is applied to a product to create them at once."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="work_item_templates")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    default_project = models.ForeignKey(
        "db.Project", on_delete=models.SET_NULL, null=True, blank=True, related_name="default_work_item_templates"
    )
    # Neighbouring tasks are linked "blocked by" in the order of the steps.
    link_sequence = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    sort_order = models.FloatField(default=65535)

    def __str__(self):
        return f"{self.name} <{self.workspace_id}>"

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "name"],
                condition=Q(deleted_at__isnull=True),
                name="work_item_template_unique_name_workspace_when_deleted_at_null",
            )
        ]
        verbose_name = "Work Item Template"
        verbose_name_plural = "Work Item Templates"
        db_table = "work_item_templates"
        ordering = ("sort_order", "created_at")


class WorkItemTemplateStep(BaseModel):
    """A future task of a template. Offsets and durations are in working days from day 0."""

    template = models.ForeignKey(WorkItemTemplate, on_delete=models.CASCADE, related_name="steps")
    sort_order = models.FloatField(default=65535)
    name = models.CharField(max_length=255)
    description_html = models.TextField(blank=True, default="<p></p>")
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="work_item_template_steps",
    )
    priority = models.CharField(max_length=30, choices=PRIORITY_CHOICES, default="none")
    start_offset_days = models.PositiveIntegerField(default=0)
    duration_days = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.name} <{self.template_id}>"

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(duration_days__gte=1),
                name="work_item_template_step_duration_at_least_one_day",
            )
        ]
        verbose_name = "Work Item Template Step"
        verbose_name_plural = "Work Item Template Steps"
        db_table = "work_item_template_steps"
        ordering = ("sort_order", "created_at")


class TemplateApplication(BaseModel):
    """One use of a template on a product: where the tasks went and from which day they count."""

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="template_applications")
    template = models.ForeignKey(
        WorkItemTemplate, on_delete=models.SET_NULL, null=True, blank=True, related_name="applications"
    )
    # The name survives the template.
    template_name = models.CharField(max_length=255)
    product = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="template_applications")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="template_applications")
    start_date = models.DateField()

    def __str__(self):
        return f"{self.template_name} -> {self.product_id}"

    class Meta:
        verbose_name = "Template Application"
        verbose_name_plural = "Template Applications"
        db_table = "template_applications"
        ordering = ("-created_at",)


class TemplateApplicationItem(BaseModel):
    """A task created by an application, with the step it came from."""

    application = models.ForeignKey(TemplateApplication, on_delete=models.CASCADE, related_name="items")
    issue = models.ForeignKey("db.Issue", on_delete=models.CASCADE, related_name="template_application_items")
    step_index = models.PositiveIntegerField()

    def __str__(self):
        return f"{self.application_id}:{self.step_index}"

    class Meta:
        verbose_name = "Template Application Item"
        verbose_name_plural = "Template Application Items"
        db_table = "template_application_items"
        ordering = ("step_index",)
