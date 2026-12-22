# Adds the trial start date to workspaces.
#
# Django evaluates a callable default once for the whole AddField, so every
# existing workspace gets the migration time: all current workspaces start a
# fresh 14-day trial on the day this is released.

import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("db", "0159_project_close_in_nullable"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspace",
            name="trial_started_at",
            field=models.DateTimeField(
                default=django.utils.timezone.now,
                verbose_name="Trial Started At",
            ),
        ),
    ]
