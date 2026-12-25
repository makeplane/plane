# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Register the flag of the AI assistant.

The row starts inactive, which is what "on by default" is stored as, and every
plan is granted it.
"""

# Django imports
from django.db import migrations

CODE = "ai_assistant"


def register_flag(apps, schema_editor):
    FeatureFlag = apps.get_model("billing", "FeatureFlag")
    Plan = apps.get_model("billing", "Plan")
    PlanFeatureFlag = apps.get_model("billing", "PlanFeatureFlag")
    flag, _ = FeatureFlag.objects.get_or_create(
        code=CODE,
        defaults={
            "name": "دستیار هوش مصنوعی",
            "description": "گفتگو با دستیاری که کارها را با مجوز کاربر می‌خواند و پس از تأیید تغییر می‌دهد.",
            "category": "ai",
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
    dependencies = [("billing", "0055_ai_packs")]

    operations = [migrations.RunPython(register_flag, unregister_flag)]
