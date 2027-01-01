# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import StateGroup

# Set by the server: created_by and updated_by in BaseModel.save(), deleted_at on delete
AUDIT_FIELDS = ("created_by", "updated_by", "deleted_at")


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


class ReadOnlyAuditFieldsMixin:
    """Make the audit fields read-only on a ``ModelSerializer``.

    This is not in ``Meta.read_only_fields`` because the ``Meta`` of a subclass replaces its parent's.
    """

    def get_extra_kwargs(self):
        extra_kwargs = super().get_extra_kwargs()
        for field_name in AUDIT_FIELDS:
            extra_kwargs[field_name] = {**extra_kwargs.get(field_name, {}), "read_only": True}
        return extra_kwargs


def writable_data(serializer, data):
    """Return ``data`` without the keys that are read-only fields on the bound ``serializer``.

    Read-only fields are ignored on save, so callers use this to keep them out of
    activity and webhook payloads too.
    """
    return {key: value for key, value in data.items() if not getattr(serializer.fields.get(key), "read_only", False)}


def save_validated_fields(instance, validated_data):
    """Set ``validated_data`` on ``instance`` and write only those fields, plus who changed it and when.

    ``ModelSerializer.update`` writes every column, which reverts what another request saved
    after ``instance`` was read.
    """
    for field, value in validated_data.items():
        setattr(instance, field, value)
    update_fields = {*validated_data, "updated_at", "updated_by"}
    if instance.state_id is None:
        # Issue.save assigns the default state
        update_fields.add("state")
    instance.save(update_fields=update_fields)
    return instance
