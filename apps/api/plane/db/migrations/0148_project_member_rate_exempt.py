# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("db", "0147_member_rate_per_currency")]

    operations = [
        migrations.AddField(
            model_name="projectmember",
            name="rate_exempt",
            field=models.BooleanField(default=False),
        ),
    ]
