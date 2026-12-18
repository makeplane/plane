# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# BIH: portfolios (≈ Plane Pro "Initiatives") + the project metadata Community lacks
# (Pro "Project States", dates, priority) + project health updates (Pro "Project Updates").
# Kept in separate tables so the upstream `projects` table is never altered.

from django.db import models
from django.db.models import Q

from .base import BaseModel


class Portfolio(BaseModel):
    STATE_CHOICES = (
        ("draft", "Draft"),
        ("planned", "Planned"),
        ("active", "Active"),
        ("completed", "Completed"),
        ("closed", "Closed"),
    )

    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="portfolios")
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True, default="")
    logo_props = models.JSONField(default=dict, blank=True)
    lead = models.ForeignKey("db.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="led_portfolios")
    state = models.CharField(max_length=20, choices=STATE_CHOICES, default="draft")
    start_date = models.DateField(null=True, blank=True)
    target_date = models.DateField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Portfolio"
        verbose_name_plural = "Portfolios"
        db_table = "portfolios"
        ordering = ("-created_at",)

    def __str__(self):
        return self.name


class PortfolioProject(BaseModel):
    portfolio = models.ForeignKey(Portfolio, on_delete=models.CASCADE, related_name="portfolio_projects")
    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="portfolio_links")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="portfolio_projects")
    sort_order = models.FloatField(default=65535)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["portfolio", "project"],
                condition=Q(deleted_at__isnull=True),
                name="portfolio_project_unique_when_deleted_at_null",
            )
        ]
        verbose_name = "Portfolio Project"
        verbose_name_plural = "Portfolio Projects"
        db_table = "portfolio_projects"
        ordering = ("sort_order", "created_at")

    def __str__(self):
        return f"{self.portfolio_id} {self.project_id}"


class ProjectPlanning(BaseModel):
    STATE_CHOICES = (
        ("draft", "Draft"),
        ("planning", "Planning"),
        ("execution", "Execution"),
        ("monitoring", "Monitoring"),
        ("completed", "Completed"),
        ("cancelled", "Cancelled"),
    )
    PRIORITY_CHOICES = (
        ("urgent", "Urgent"),
        ("high", "High"),
        ("medium", "Medium"),
        ("low", "Low"),
        ("none", "None"),
    )

    project = models.OneToOneField("db.Project", on_delete=models.CASCADE, related_name="planning")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="project_plannings")
    state = models.CharField(max_length=20, choices=STATE_CHOICES, default="draft")
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default="none")
    start_date = models.DateField(null=True, blank=True)
    target_date = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "Project Planning"
        verbose_name_plural = "Project Plannings"
        db_table = "project_plannings"

    def __str__(self):
        return f"{self.project_id} {self.state}"


class ProjectUpdate(BaseModel):
    HEALTH_CHOICES = (
        ("on_track", "On track"),
        ("at_risk", "At risk"),
        ("off_track", "Off track"),
    )

    project = models.ForeignKey("db.Project", on_delete=models.CASCADE, related_name="health_updates")
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="project_updates")
    health = models.CharField(max_length=20, choices=HEALTH_CHOICES)
    description = models.TextField(blank=True, default="")
    # progress snapshot at posting time, as Pro records it
    completed_issues = models.PositiveIntegerField(default=0)
    total_issues = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Project Update"
        verbose_name_plural = "Project Updates"
        db_table = "project_updates"
        ordering = ("-created_at",)

    def __str__(self):
        return f"{self.project_id} {self.health}"
