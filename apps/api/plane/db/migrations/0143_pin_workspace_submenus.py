# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Pin Views, Analytics and Archives in the Workspace menu for existing users.

They used to be unpinned by default, so they only showed behind "More". New preference rows
are now created pinned (see WorkspaceUserPreferenceViewSet.get). This updates rows that already
exist, including ones a user had left unpinned, so the new default reaches everyone.
This cannot be undone: the previous per-user state is not stored.
"""

# Django imports
from django.db import migrations

WORKSPACE_SUBMENU_KEYS = ("views", "analytics", "archives")


def pin_workspace_submenus(apps, schema_editor):
    WorkspaceUserPreference = apps.get_model("db", "WorkspaceUserPreference")
    WorkspaceUserPreference._base_manager.filter(
        key__in=WORKSPACE_SUBMENU_KEYS,
        is_pinned=False,
        deleted_at__isnull=True,
    ).update(is_pinned=True)


class Migration(migrations.Migration):
    dependencies = [("db", "0142_issue_progress")]

    operations = [migrations.RunPython(pin_workspace_submenus, migrations.RunPython.noop)]
