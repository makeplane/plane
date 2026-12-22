# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Register the flag for the work items count option of the project report.

Same convention as 0027: granted to every plan, and the catalogue row starts
inactive so nothing is gated until an operator turns it on. A missing or inactive
row means the option is offered to every workspace, so the report always has at
least one attribute to show. The option is an internal layout choice, so the row
is not public.
"""

# Django imports
from django.db import migrations

CODE = "project_report_work_items"


def register_flag(apps, schema_editor):
    FeatureFlag = apps.get_model("billing", "FeatureFlag")
    Plan = apps.get_model("billing", "Plan")
    PlanFeatureFlag = apps.get_model("billing", "PlanFeatureFlag")
    flag, _ = FeatureFlag.objects.get_or_create(
        code=CODE,
        defaults={
            "name": "گزارش آیتم‌های کاری پروژه‌ها",
            "description": "گزارش پیشرفت پروژه بر اساس تعداد آیتم‌های کاری، برای پروژه‌هایی که Attribute ندارند یا کنار Attribute‌ها.",
            "category": "general",
            "limit_type": "boolean",
            "unit_label": "",
            "is_active": False,
            "is_public": False,
        },
    )
    for plan in Plan.objects.all():
        PlanFeatureFlag.objects.get_or_create(plan=plan, feature_flag=flag, defaults={"is_enabled": True})


def unregister_flag(apps, schema_editor):
    apps.get_model("billing", "FeatureFlag").objects.filter(code=CODE).delete()


class Migration(migrations.Migration):
    dependencies = [("billing", "0042_register_state_rollup_flag")]

    operations = [migrations.RunPython(register_flag, unregister_flag)]
