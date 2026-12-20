# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Register the flags of the cost and the capacity tabs of the company dashboard.

Same convention as 0039: granted to every plan, and the catalogue row starts
inactive so nothing is gated until an operator turns it on.
"""

# Django imports
from django.db import migrations

FLAGS = (
    {
        "code": "company_dashboard_cost",
        "name": "هزینه‌ها در داشبورد شرکت",
        "description": "بودجه در برابر هزینه‌ی واقعی پروژه‌ها و هزینه‌ی ساعت‌های ثبت‌شده، به تفکیک واحد پولی.",
    },
    {
        "code": "company_dashboard_capacity",
        "name": "ظرفیت اعضا در داشبورد شرکت",
        "description": "زمان تخصیصی هر عضو در برابر ساعت‌های ثبت‌شده‌اش، با بار کاری و بهره‌وری.",
    },
)


def register_flags(apps, schema_editor):
    FeatureFlag = apps.get_model("billing", "FeatureFlag")
    Plan = apps.get_model("billing", "Plan")
    PlanFeatureFlag = apps.get_model("billing", "PlanFeatureFlag")
    for spec in FLAGS:
        flag, _ = FeatureFlag.objects.get_or_create(
            code=spec["code"],
            defaults={
                "name": spec["name"],
                "description": spec["description"],
                "category": "general",
                "limit_type": "boolean",
                "unit_label": "",
                "is_active": False,
                "is_public": True,
            },
        )
        for plan in Plan.objects.all():
            PlanFeatureFlag.objects.get_or_create(plan=plan, feature_flag=flag, defaults={"is_enabled": True})


def unregister_flags(apps, schema_editor):
    apps.get_model("billing", "FeatureFlag").objects.filter(code__in=[spec["code"] for spec in FLAGS]).delete()


class Migration(migrations.Migration):
    dependencies = [("billing", "0039_register_time_allocation_flag")]

    operations = [migrations.RunPython(register_flags, unregister_flags)]
