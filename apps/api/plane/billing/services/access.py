# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Trial window and kill switch for the workspace access gate.

Nothing here imports ``entitlements``: the access state in ``entitlements``
imports this module, so the reverse import would be a cycle.
"""

from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

TRIAL_DAYS = 14


def gate_enabled() -> bool:
    """Whether the gate is enforced. Read at call time so tests can override it."""
    return bool(getattr(settings, "WORKSPACE_ACCESS_GATE_ENABLED", False))


def trial_ends_at(workspace) -> datetime:
    """The first instant the workspace is no longer in its trial."""
    return workspace.trial_started_at + timedelta(days=TRIAL_DAYS)


def is_in_trial(workspace, now: datetime | None = None) -> bool:
    """True while ``now`` is strictly before the end of the trial."""
    current = now if now is not None else timezone.now()
    return current < trial_ends_at(workspace)
