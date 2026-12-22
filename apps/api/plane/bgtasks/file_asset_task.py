# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import os
from datetime import timedelta

# Django imports
from django.db import transaction
from django.utils import timezone

# Third party imports
from celery import shared_task

# Module imports
from plane.db.models import FileAsset
from plane.license.models import InstanceConfiguration
from plane.settings.storage import S3Storage

# S3 deletes at most 1000 objects per request
BATCH_SIZE = 1000


def _first_run_at():
    """When this cleanup first ran on the instance; stored, because it must not move on later runs.

    Older versions left is_uploaded=False on files sent through the multipart endpoints. Such a row can have the same
    columns as an upload that was never confirmed, so only its age tells that it may hold a complete file.
    """
    first_run, _ = InstanceConfiguration.objects.get_or_create(
        key="UNCONFIRMED_UPLOAD_CLEANUP_FIRST_RUN", defaults={"category": "STORAGE"}
    )
    return first_run.created_at


@shared_task
def delete_unuploaded_file_asset():
    """Delete unuploaded file assets older than a certain number of days, with their stored objects."""
    unuploaded = FileAsset.objects.filter(
        is_uploaded=False,
        created_at__gte=_first_run_at(),
        created_at__lt=timezone.now() - timedelta(days=int(os.environ.get("UNUPLOADED_ASSET_DELETE_DAYS", "7"))),
        # Set for every presigned upload; keeps multipart files of an API server still, or again, on an older version
        attributes__has_key="type",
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
            object_names = {key for key in keys.values() if key and key not in in_use}
            failed = object_names.difference(storage.delete_files(list(object_names)) if object_names else [])
            # Keep the row of an object that is still there, so the next run tries again
            FileAsset.objects.filter(pk__in=[pk for pk, key in keys.items() if key not in failed]).delete()
