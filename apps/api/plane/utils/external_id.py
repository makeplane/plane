# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.


def external_pair_conflict(queryset, instance, data):
    """The row that already has the external pair an update would give ``instance``, or None.

    The pair is the ``external_id`` and ``external_source`` the row has after the
    update: each comes from ``data`` when it is sent, else from ``instance``.
    Pass the serializer's ``validated_data``, so the values are compared as they
    will be saved (trimmed, numbers as text).
    Only rows of ``queryset`` other than ``instance`` count. Nothing is checked
    when the update touches neither field, keeps the row's own pair, or leaves
    the row without an external id or source: like create, only a complete pair
    can conflict.
    """
    if "external_id" not in data and "external_source" not in data:
        return None
    external_id = data.get("external_id", instance.external_id)
    external_source = data.get("external_source", instance.external_source)
    if not external_id or not external_source:
        return None
    # Keeping the row's own pair is never a new conflict, even where duplicates
    # already exist, so an importer re-sending a row's pair keeps working.
    if (external_id, external_source) == (instance.external_id, instance.external_source):
        return None
    return queryset.filter(external_id=external_id, external_source=external_source).exclude(pk=instance.pk).first()
