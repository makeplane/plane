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
# with the migration that registers it.
DEFAULT_ON_FOR_NEW_PLANS = (
    "multi_currency_hourly_rate",
    "member_rate_required",
    "design_system",
    "design_system_template",
    "analytic",
    "home_tabs",
    "project_report",
    "project_report_work_items",
    "workflow_settings",
    "work_item_progress",
    "teams",
    "project_dashboard",
    "estimate_accuracy",
    "company_dashboard",
    "team_dashboard",
    "project_currency",
    "project_manager_role",
    "subtask_card_hierarchy",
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
