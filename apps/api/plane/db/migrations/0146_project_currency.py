# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Give every project a currency.

An existing project takes the currency its cost was counted in: that of its cost attribute in use,
else of its newest one. Its other cost attributes are relabelled to match. Nothing is converted.
"""

from django.db import migrations, models


def backfill_project_currency(apps, schema_editor):
    Estimate = apps.get_model("db", "Estimate")
    Project = apps.get_model("db", "Project")
    costs = Estimate.objects.filter(type="cost", deleted_at__isnull=True).exclude(currency="")

    chosen = {}
    # the attribute in use first, then the newest
    for project_id, currency in costs.order_by("project_id", "-last_used", "-created_at").values_list(
        "project_id", "currency"
    ):
        chosen.setdefault(project_id, currency)

    for project_id, currency in chosen.items():
        Project.objects.filter(pk=project_id).update(currency=currency)
        costs.filter(project_id=project_id).exclude(currency=currency).update(currency=currency)


class Migration(migrations.Migration):
    dependencies = [("db", "0145_team_member_role")]

    operations = [
        migrations.AddField(
            model_name="project",
            name="currency",
            field=models.CharField(
                choices=[
                    ("IRR", "Rial"),
                    ("USD", "US Dollar"),
                    ("EUR", "Euro"),
                    ("CNY", "Yuan"),
                    ("RUB", "Ruble"),
                    ("AED", "Dirham"),
                ],
                default="IRR",
                max_length=3,
            ),
        ),
        migrations.RunPython(backfill_project_currency, migrations.RunPython.noop),
    ]
