# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("db", "0152_mindmap_node_module_no_constraint")]

    operations = [
        migrations.AddField(
            model_name="project",
            name="mindmap_view",
            field=models.BooleanField(default=True),
        ),
    ]
