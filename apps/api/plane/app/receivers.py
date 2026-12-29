# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Background work queued in response to ``plane.core.signals`` domain events.

Imported from ``AppApiConfig.ready()``, so these receivers are connected in
every web, worker and management-command process.
"""

# Django imports
from django.dispatch import receiver

# Module imports
from plane.core import signals
from plane.bgtasks.workspace_seed_task import workspace_seed


@receiver(signals.workspace_created, weak=False, dispatch_uid="app.workspace_created")
def on_workspace_created(sender, workspace, user, **kwargs):
    """Queue the demo content a new workspace starts with."""
    workspace_seed.delay(workspace.id)
