# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Grant default-on flags to plans created after the flag was registered.

The registration migrations grant a flag to the plans that exist when they run.
A plan created later would otherwise start without the grant, so the flag would
be off for it. This receiver closes that gap for every creation path (admin API,
shell, scripts).
"""

# Django imports
from django.db.models.signals import post_save
from django.dispatch import receiver

# Module imports
from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag

# Flag codes that every new plan is granted, enabled. Add a code here together
# with the migration that registers it. Number limits ("projects") are left out:
# a grant without a number is refused anyway, so an operator sets it per plan.
DEFAULT_ON_FOR_NEW_PLANS = (
    "chat",
    "public_pricing",
    "multi_month_billing",
    "multi_currency_hourly_rate",
    "member_rate_required",
    "design_system",
    "design_system_template",
    "analytic",
    "home_tabs",
    "project_report",
    "project_report_work_items",
    "workflow_settings",
    "workflow_engine",
    "work_item_progress",
    "teams",
    "project_dashboard",
    "estimate_accuracy",
    "company_dashboard",
    "team_dashboard",
    "project_currency",
    "project_manager_role",
    "subtask_card_hierarchy",
    "ai_features",
    "analytics",
    "auto_state_rollup",
    "company_dashboard_capacity",
    "company_dashboard_cost",
    "cycles",
    "editor_references",
    "estimate_cost",
    "estimate_rollup",
    "estimate_spend",
    "estimate_time",
    "estimates",
    "external_notification_channels",
    "intake",
    "member_hourly_rate",
    "module_hierarchy",
    "modules",
    "multiple_estimates",
    "pages",
    "project_mindmap",
    "role_access_matrix",
    "running_timer_indicator",
    "task_blocking",
    "time_allocation",
    "time_tracking",
    "views",
    "webhooks",
    "work_item_extra_sections",
    "work_item_log",
)


@receiver(
    post_save,
    sender=Plan,
    dispatch_uid="billing_grant_default_flags_to_new_plan",
)
def grant_default_flags_to_new_plan(sender, instance, created, raw=False, **kwargs):
    # raw=True is a fixture load; those rows carry their own grants.
    if not created or raw:
        return

    for flag in FeatureFlag.objects.filter(code__in=DEFAULT_ON_FOR_NEW_PLANS):
        PlanFeatureFlag.objects.get_or_create(
            plan=instance,
            feature_flag=flag,
            defaults={"is_enabled": True},
        )
