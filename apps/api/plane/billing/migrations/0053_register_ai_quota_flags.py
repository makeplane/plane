# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Register the token shares of a plan.

The rows start inactive, which is what "on by default" is stored as, and every plan
is granted them with the default shares, which the instance admin can change.
"""

# Django imports
from django.db import migrations

FLAGS = [
    ("ai_tokens_5h", "سهم توکن ۵ ساعته", "توکن هوش مصنوعی هر ورک‌اسپیس در هر ۵ ساعت.", 200_000),
    ("ai_tokens_daily", "سهم توکن روزانه", "توکن هوش مصنوعی هر ورک‌اسپیس در هر روز.", 1_000_000),
    ("ai_tokens_weekly", "سهم توکن هفتگی", "توکن هوش مصنوعی هر ورک‌اسپیس در هر هفته.", 4_000_000),
]


def register_flags(apps, schema_editor):
    FeatureFlag = apps.get_model("billing", "FeatureFlag")
    Plan = apps.get_model("billing", "Plan")
    PlanFeatureFlag = apps.get_model("billing", "PlanFeatureFlag")
    for code, name, description, share in FLAGS:
        flag, _ = FeatureFlag.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "description": description,
                "category": "ai",
                "limit_type": "number",
                "unit_label": "توکن",
                "is_active": False,
                "is_public": True,
            },
        )
        for plan in Plan.objects.all():
            PlanFeatureFlag.objects.get_or_create(
                plan=plan, feature_flag=flag, defaults={"is_enabled": True, "limit_value": share}
            )


def unregister_flags(apps, schema_editor):
    apps.get_model("billing", "FeatureFlag").objects.filter(code__in=[flag[0] for flag in FLAGS]).delete()


class Migration(migrations.Migration):
    dependencies = [("billing", "0052_register_multi_month_billing_flag")]

    operations = [migrations.RunPython(register_flags, unregister_flags)]
