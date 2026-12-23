# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Join the two branches that grew from 0044: the sub-item card flag and the workflow engine."""

# Django imports
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("billing", "0045_register_subtask_card_hierarchy_flag"),
        ("billing", "0047_renewal_schedule_switch"),
    ]

    operations = []
