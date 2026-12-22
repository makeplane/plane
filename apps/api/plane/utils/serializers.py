# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import StateGroup


def validate_auto_close_state(project, data):
    """While auto-close is on, a project's ``default_state`` must be a cancelled state or null.

    ``project`` is None on create. A stored state is only checked when auto-close is being turned on,
    so that other updates, like changing the months, still work.
    """
    was_on = bool(project and project.close_in)
    if not data.get("close_in", was_on):
        return
    stored = project.default_state if project and not was_on else None
    state = data.get("default_state", stored)
    if state is not None and state.group != StateGroup.CANCELLED.value:
        raise serializers.ValidationError(
            {"default_state": ["Default state should be a cancelled state while auto-close is on"]}
        )


def writable_data(serializer, data):
    """Return ``data`` without the keys that are read-only fields on the bound ``serializer``.

    Read-only fields are ignored on save, so callers use this to keep them out of
    activity and webhook payloads too.
    """
    return {key: value for key, value in data.items() if not getattr(serializer.fields.get(key), "read_only", False)}
