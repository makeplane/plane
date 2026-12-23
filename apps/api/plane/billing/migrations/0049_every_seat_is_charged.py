# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A price is now the base price plus every seat.

What people already paid for must not shrink: subscriptions and unpaid orders of
a plan that included seats in its base price keep that many seats. Base prices
are left alone, an instance admin sets them.
"""

from django.db import migrations, models


def move_included_seats_to_subscriptions(apps, schema_editor):
    Plan = apps.get_model("billing", "Plan")
    Subscription = apps.get_model("billing", "Subscription")
    Invoice = apps.get_model("billing", "Invoice")
    for plan in Plan.objects.filter(included_seats__gt=0):
        short = {"plan": plan, "seats__lt": plan.included_seats}
        Subscription.objects.filter(**short).update(seats=plan.included_seats)
        Invoice.objects.filter(status="issued", **short).update(seats=plan.included_seats)
    Plan.objects.update(included_seats=0)


class Migration(migrations.Migration):
    dependencies = [("billing", "0048_merge_subtask_cards_and_workflow")]

    operations = [
        migrations.AlterField(
            model_name="plan",
            name="included_seats",
            field=models.PositiveIntegerField(default=0, verbose_name="Included Seats"),
        ),
        migrations.RunPython(move_included_seats_to_subscriptions, migrations.RunPython.noop),
    ]
