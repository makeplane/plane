# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("db", "0153_project_mindmap_view")]

    operations = [
        migrations.AlterField(
            model_name="profile",
            name="calendar_system",
            field=models.CharField(
                choices=[("gregorian", "Gregorian"), ("persian", "Persian"), ("hijri", "Hijri")],
                default="gregorian",
                max_length=16,
            ),
        ),
    ]
