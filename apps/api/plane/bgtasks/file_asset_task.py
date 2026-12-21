# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import os
from datetime import timedelta

# Django imports
from django.db import transaction
from django.utils import timezone
from django.db.models import Q

# Third party imports
from celery import shared_task

# Module imports
from plane.db.models import FileAsset
from plane.settings.storage import S3Storage

# S3 deletes at most 1000 objects per request
BATCH_SIZE = 1000


@shared_task
def delete_unuploaded_file_asset():
    """Delete unuploaded file assets older than a certain number of days, with their stored objects."""
    unuploaded = FileAsset.objects.filter(
        Q(created_at__lt=timezone.now() - timedelta(days=int(os.environ.get("UNUPLOADED_ASSET_DELETE_DAYS", "7"))))
        & Q(is_uploaded=False)
    )
    asset_ids = list(unuploaded.values_list("pk", flat=True))
    storage = S3Storage()

    for start in range(0, len(asset_ids), BATCH_SIZE):
        with transaction.atomic():
            # Lock the rows, so an upload confirmed in the meantime is either skipped here or waits
            batch = unuploaded.filter(pk__in=asset_ids[start : start + BATCH_SIZE]).select_for_update()
            keys = dict(batch.values_list("pk", "asset"))
            # Another row may use the same object; a soft-deleted one can still be restored
            in_use = set(
                FileAsset.all_objects.filter(asset__in=keys.values())
                .exclude(pk__in=keys)
                .values_list("asset", flat=True)
            )
            object_names = [key for key in keys.values() if key and key not in in_use]
            # Keep the rows when storage fails, so the next run tries again
            if not object_names or storage.delete_files(object_names):
                FileAsset.objects.filter(pk__in=keys).delete()
