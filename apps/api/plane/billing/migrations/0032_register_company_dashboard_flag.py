# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Register the flag for the company dashboard.

Same convention as 0031: granted to every plan, and the catalogue row starts
inactive so nothing is gated until an operator turns it on. Until then a
missing or inactive row means the page stays available to every workspace.
"""

# Django imports
from django.db import migrations

CODE = "company_dashboard"


def register_flag(apps, schema_editor):
    FeatureFlag = apps.get_model("billing", "FeatureFlag")
    Plan = apps.get_model("billing", "Plan")
    PlanFeatureFlag = apps.get_model("billing", "PlanFeatureFlag")
    flag, _ = FeatureFlag.objects.get_or_create(
        code=CODE,
        defaults={
            "name": "داشبورد شرکت",
            "description": "وضعیت پروژه‌ها و عملکرد اعضا در همه‌ی ورک‌اسپیس‌هایی که کاربر مدیر آن‌هاست.",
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
    dependencies = [("billing", "0031_register_estimate_accuracy_flag")]

    operations = [migrations.RunPython(register_flag, unregister_flag)]
