# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("db", "0146_project_currency")]

    operations = [
        migrations.RemoveConstraint(
            model_name="memberhourlyrate",
            name="member_hourly_rate_unique_day_when_deleted_at_null",
        ),
        migrations.AddConstraint(
            model_name="memberhourlyrate",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True)),
                fields=("workspace", "member", "currency", "effective_from"),
                name="member_hourly_rate_unique_currency_day_when_not_deleted",
            ),
        ),
    ]
