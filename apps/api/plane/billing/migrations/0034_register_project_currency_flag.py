# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Register the flag for a project's currency.

Same convention as 0033: granted to every plan, and the catalogue row starts
inactive so nothing is gated until an operator turns it on. Until then a
missing or inactive row means the capability stays available to every workspace.
"""

# Django imports
from django.db import migrations

CODE = "project_currency"


def register_flag(apps, schema_editor):
    FeatureFlag = apps.get_model("billing", "FeatureFlag")
    Plan = apps.get_model("billing", "Plan")
    PlanFeatureFlag = apps.get_model("billing", "PlanFeatureFlag")
    flag, _ = FeatureFlag.objects.get_or_create(
        code=CODE,
        defaults={
            "name": "واحد پول پروژه",
            "description": "تعیین واحد پولی که مبالغ هر پروژه با آن محاسبه و نمایش داده می‌شود.",
            "category": "general",
            "limit_type": "boolean",
            "unit_label": "",
            "is_active": False,
            "is_public": True,
        },
    )
    for plan in Plan.objects.all():
        PlanFeatureFlag.objects.get_or_create(plan=plan, feature_flag=flag, defaults={"is_enabled": True})


def unregister_flag(apps, schema_editor):
    apps.get_model("billing", "FeatureFlag").objects.filter(code=CODE).delete()


class Migration(migrations.Migration):
    dependencies = [("billing", "0033_register_team_dashboard_flag")]

    operations = [migrations.RunPython(register_flag, unregister_flag)]
