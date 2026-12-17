# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from celery import shared_task

# Module imports
from plane.bgtasks.outbox_task import outbox_atomic
from plane.db.models import FileAsset
from plane.settings.storage import S3Storage
from plane.utils.exception_logger import log_exception


def _execute_get_asset_object_metadata(asset_id, _outbox_consume=None):
    try:
        asset = FileAsset.objects.get(pk=asset_id)
    except FileAsset.DoesNotExist:
        if _outbox_consume is not None:
            _outbox_consume()
        return

    storage = S3Storage()
    metadata = storage.get_object_metadata(object_name=asset.asset.name)
    with outbox_atomic():
        if _outbox_consume is not None and not _outbox_consume():
            return
        asset.storage_metadata = metadata
        asset.save(update_fields=["storage_metadata"])


@shared_task
def get_asset_object_metadata(asset_id):
    try:
        _execute_get_asset_object_metadata(asset_id)
        return
    except Exception as e:
        log_exception(e)
        return


get_asset_object_metadata._outbox_runner = _execute_get_asset_object_metadata
