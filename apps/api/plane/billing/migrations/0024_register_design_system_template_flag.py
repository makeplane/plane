# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Register the flag for the UI kit template selector on the design-system pages.

Same convention as 0012, 0022 and 0023: granted to every plan, and the catalogue
row starts inactive so nothing is gated until an operator turns it on. The
selector is internal (the design-system pages), so the row is not public.
"""

# Django imports
from django.db import migrations

CODE = "design_system_template"


def register_flag(apps, schema_editor):
    FeatureFlag = apps.get_model("billing", "FeatureFlag")
    Plan = apps.get_model("billing", "Plan")
    PlanFeatureFlag = apps.get_model("billing", "PlanFeatureFlag")
    flag, _ = FeatureFlag.objects.get_or_create(
        code=CODE,
        defaults={
            "name": "قالب UI Kit (Modern)",
            "description": "انتخاب قالب UI Kit در صفحهٔ Design System و Playground؛ قالب اول Modern با ظاهر نزدیک به ClickUp.",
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
    dependencies = [("billing", "0023_register_design_system_flag")]

    operations = [migrations.RunPython(register_flag, unregister_flag)]
