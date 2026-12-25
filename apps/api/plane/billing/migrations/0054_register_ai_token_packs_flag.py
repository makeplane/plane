# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Register the flag of buying extra token packs.

The row starts inactive, which is what "on by default" is stored as, and every
plan is granted it.
"""

# Django imports
from django.db import migrations

CODE = "ai_token_packs"


def register_flag(apps, schema_editor):
    FeatureFlag = apps.get_model("billing", "FeatureFlag")
    Plan = apps.get_model("billing", "Plan")
    PlanFeatureFlag = apps.get_model("billing", "PlanFeatureFlag")
    flag, _ = FeatureFlag.objects.get_or_create(
        code=CODE,
        defaults={
            "name": "خرید بستهٔ توکن",
            "description": "خرید بستهٔ اضافهٔ توکن هوش مصنوعی از کیف پول.",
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
    dependencies = [("billing", "0053_register_ai_quota_flags")]

    operations = [migrations.RunPython(register_flag, unregister_flag)]
