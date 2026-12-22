# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Set by the server: created_by and updated_by in BaseModel.save(), deleted_at on delete
AUDIT_FIELDS = ("created_by", "updated_by", "deleted_at")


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
