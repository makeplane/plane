# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("db", "0154_profile_calendar_system_hijri")]

    operations = [
        migrations.AddField(
            model_name="projectmember",
            name="time_allocation_percent",
            field=models.PositiveSmallIntegerField(
                blank=True,
                null=True,
                validators=[
                    django.core.validators.MinValueValidator(0),
                    django.core.validators.MaxValueValidator(100),
                ],
            ),
        ),
    ]
