# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Register the flag for the design-system reference page.

Same convention as 0012 and 0022: granted to every plan, and the catalogue row
starts inactive so nothing is gated until an operator turns it on. The page is
internal (no sign-in, not listed to workspaces), so the row is not public.
"""

# Django imports
from django.db import migrations

CODE = "design_system"


def register_flag(apps, schema_editor):
    FeatureFlag = apps.get_model("billing", "FeatureFlag")
    Plan = apps.get_model("billing", "Plan")
    PlanFeatureFlag = apps.get_model("billing", "PlanFeatureFlag")
    flag, _ = FeatureFlag.objects.get_or_create(
        code=CODE,
        defaults={
            "name": "صفحهٔ مرجع طراحی (Design System)",
            "description": "صفحهٔ زندهٔ نمایش همهٔ کامپوننت‌های پلین برای بررسی طراحی در تم روشن و تیره.",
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
    dependencies = [("billing", "0022_register_editor_references_flag")]

    operations = [migrations.RunPython(register_flag, unregister_flag)]
