# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0149_project_manager_role"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspacemember",
            name="default_project_manager",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="workspacememberinvite",
            name="default_project_manager",
            field=models.BooleanField(default=False),
        ),
    ]
