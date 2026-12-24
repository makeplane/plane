# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.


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
