# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Cycle and module delete used to be part of ``work_item.delete``.

They are capabilities of their own now. Stored rows are copied to both, so an instance or a
workspace that narrowed deleting keeps the same answer for cycles and modules.
"""

# Django imports
from django.db import migrations

OLD_CODE = "work_item.delete"
NEW_CODES = ("cycle.delete", "module.delete")


def copy_delete_rows(apps, schema_editor):
    InstanceAccessPolicy = apps.get_model("db", "InstanceAccessPolicy")
    WorkspaceAccessPolicy = apps.get_model("db", "WorkspaceAccessPolicy")
    for code in NEW_CODES:
        for row in InstanceAccessPolicy.objects.filter(capability=OLD_CODE, deleted_at__isnull=True):
            InstanceAccessPolicy.objects.get_or_create(
                capability=code, role=row.role, defaults={"allowed": row.allowed}
            )
        for row in WorkspaceAccessPolicy.objects.filter(capability=OLD_CODE, deleted_at__isnull=True):
            WorkspaceAccessPolicy.objects.get_or_create(
                workspace_id=row.workspace_id, capability=code, role=row.role, defaults={"allowed": row.allowed}
            )


class Migration(migrations.Migration):
    dependencies = [("db", "0160_workspace_trial_started_at")]

    operations = [migrations.RunPython(copy_delete_rows, migrations.RunPython.noop)]
