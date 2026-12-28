# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The daily cleanup of uploads that were never confirmed removes the stored object with its row.

An object that another row references stays, and a row stays while its object could not be removed. A confirmation
and the cleanup of the same attachment wait for each other: after the cleanup there is nothing left to confirm, and
a confirmed attachment is not cleaned up. Rows from before the cleanup first ran stay with their objects: older
versions stored multipart uploads without marking them as uploaded.
"""

import time
from datetime import timedelta
from queue import Queue
from threading import Thread
from unittest import mock
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError
from django.db import connection
from django.utils import timezone

from plane.bgtasks import file_asset_task
from plane.bgtasks.file_asset_task import delete_unuploaded_file_asset
from plane.db.models import FileAsset, Issue, Project, ProjectMember
from plane.license.models import InstanceConfiguration

FIRST_RUN_KEY = "UNCONFIRMED_UPLOAD_CLEANUP_FIRST_RUN"


def _asset(workspace, /, *, key=None, age_days=8, **fields):
    """A row as the presign endpoints write it, unless ``fields`` says otherwise"""
    fields = {
        "attributes": {"name": "a.png", "type": "image/png", "size": 1024},
        "size": 1024,
        "workspace": workspace,
        "entity_type": FileAsset.EntityTypeContext.ISSUE_ATTACHMENT,
        **fields,
    }
    asset = FileAsset.objects.create(
        asset=key if key is not None else f"{workspace.id}/{uuid4().hex}-a.png",
        **fields,
    )
    # created_at is set on insert, so backdate it afterwards
    FileAsset.all_objects.filter(pk=asset.pk).update(created_at=timezone.now() - timedelta(days=age_days))
    return asset


def _is_live(asset):
    return FileAsset.objects.filter(pk=asset.pk).exists()


@pytest.fixture
def first_run(db):
    """The cleanup first ran 10 days ago"""
    InstanceConfiguration.objects.create(key=FIRST_RUN_KEY, category="STORAGE")
    InstanceConfiguration.objects.filter(key=FIRST_RUN_KEY).update(created_at=timezone.now() - timedelta(days=10))


@pytest.fixture
def s3():
    """The S3 client, which removes every object it is asked to"""
    with mock.patch("plane.settings.storage.boto3.client") as client:
        client.return_value.delete_objects.return_value = {}
        yield client.return_value


def _batches(s3):
    return [[item["Key"] for item in call.kwargs["Delete"]["Objects"]] for call in s3.delete_objects.call_args_list]


def _deleted_keys(s3):
    return sorted(key for batch in _batches(s3) for key in batch)


def _refused(operation, code="NotImplemented", status=501):
    return ClientError({"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}, operation)


@pytest.mark.unit
@pytest.mark.django_db
@pytest.mark.usefixtures("first_run")
class TestDeleteUnuploadedFileAsset:
    def test_object_is_removed_with_its_row(self, workspace, s3):
        asset = _asset(workspace)

        delete_unuploaded_file_asset()

        assert _deleted_keys(s3) == [asset.asset.name]
        assert not _is_live(asset)

    def test_confirmed_and_recent_uploads_are_kept(self, workspace, s3):
        kept = [_asset(workspace, is_uploaded=True), _asset(workspace, age_days=6)]

        delete_unuploaded_file_asset()

        assert _deleted_keys(s3) == []
        assert all(_is_live(asset) for asset in kept)

    @pytest.mark.parametrize("deleted_at", [None, timezone.now()], ids=["live", "restorable"])
    def test_object_of_another_row_is_kept(self, workspace, s3, deleted_at):
        unconfirmed, other = _asset(workspace), _asset(workspace)
        shared = _asset(workspace, key=unconfirmed.asset.name, is_uploaded=True, deleted_at=deleted_at)

        delete_unuploaded_file_asset()

        assert _deleted_keys(s3) == [other.asset.name]
        assert not _is_live(unconfirmed)
        assert _is_live(shared) is (deleted_at is None)

    def test_only_the_row_of_an_object_that_was_not_removed_is_kept_for_the_next_run(self, workspace, s3):
        failing, other = _asset(workspace), _asset(workspace)
        error = {"Key": failing.asset.name, "Code": "InternalError", "Message": "We encountered an internal error."}
        s3.delete_objects.return_value = {"Deleted": [{"Key": other.asset.name}], "Errors": [error]}

        delete_unuploaded_file_asset()

        assert _is_live(failing)
        assert not _is_live(other)

        s3.delete_objects.reset_mock()
        s3.delete_objects.return_value = {"Deleted": [{"Key": failing.asset.name}]}

        delete_unuploaded_file_asset()

        assert _deleted_keys(s3) == [failing.asset.name]
        assert not _is_live(failing)

    def test_objects_are_removed_one_by_one_when_storage_refuses_bulk_deletes(self, workspace, s3):
        assets = [_asset(workspace) for _ in range(2)]
        s3.delete_objects.side_effect = _refused("DeleteObjects")

        delete_unuploaded_file_asset()

        assert sorted(call.kwargs["Key"] for call in s3.delete_object.call_args_list) == sorted(
            asset.asset.name for asset in assets
        )
        assert not any(_is_live(asset) for asset in assets)

    def test_rows_are_kept_when_storage_refuses_every_delete(self, workspace, s3):
        assets = [_asset(workspace) for _ in range(2)]
        s3.delete_objects.side_effect = _refused("DeleteObjects", "AccessDenied", 403)
        s3.delete_object.side_effect = _refused("DeleteObject", "AccessDenied", 403)

        delete_unuploaded_file_asset()

        assert all(_is_live(asset) for asset in assets)

    def test_row_without_a_key_does_not_reach_storage(self, workspace, s3):
        blank, other = _asset(workspace, key=""), _asset(workspace)

        delete_unuploaded_file_asset()

        assert _deleted_keys(s3) == [other.asset.name]
        assert not _is_live(blank)

    def test_objects_are_removed_in_batches(self, workspace, s3, monkeypatch):
        monkeypatch.setattr(file_asset_task, "BATCH_SIZE", 2, raising=False)
        assets = [_asset(workspace) for _ in range(5)]

        delete_unuploaded_file_asset()

        assert sorted(len(batch) for batch in _batches(s3)) == [1, 2, 2]
        assert _deleted_keys(s3) == sorted(asset.asset.name for asset in assets)
        assert not any(_is_live(asset) for asset in assets)

    def test_multipart_upload_of_an_older_server_is_kept_after_the_first_run(self, workspace, s3):
        # An API server that was still, or again, on the older version
        asset = _asset(workspace, attributes={"name": "a.png", "size": 1024}, size=0)

        delete_unuploaded_file_asset()

        assert _deleted_keys(s3) == []
        assert _is_live(asset)


@pytest.mark.unit
@pytest.mark.django_db
class TestCompletedUploadOfAnOlderVersion:
    """Uploads that are complete, in the row format of each path that did not mark them as uploaded"""

    @pytest.mark.parametrize(
        "fields",
        [
            {"attributes": {}, "size": 0, "entity_type": None},
            {"attributes": {}, "size": 0, "entity_type": None, "workspace": None, "key": "user-1-a.png"},
            {"attributes": {"name": "a.png", "size": 1024}, "size": 0},
            {"attributes": {"name": "a.png"}, "size": 0, "entity_type": None, "workspace": None, "external_id": "1"},
            {"storage_metadata": {"ContentLength": 1024}},
            {},
        ],
        ids=[
            "workspace-multipart",
            "user-multipart",
            "attachment-multipart",
            "v1-attachment-multipart",
            "v1-confirm-without-the-flag",
            "same-columns-as-a-presigned-upload",
        ],
    )
    def test_row_and_object_are_kept(self, workspace, first_run, s3, fields):
        asset = _asset(workspace, age_days=11, **fields)

        delete_unuploaded_file_asset()

        s3.delete_objects.assert_not_called()
        assert _is_live(asset)

    def test_first_run_removes_nothing_and_later_runs_start_from_it(self, workspace, s3):
        older = _asset(workspace)

        delete_unuploaded_file_asset()
        first_run_at = InstanceConfiguration.objects.get(key=FIRST_RUN_KEY).created_at
        with mock.patch.object(timezone, "now", return_value=timezone.now() + timedelta(days=9)):
            newer = _asset(workspace, age_days=8)
            delete_unuploaded_file_asset()

        assert InstanceConfiguration.objects.get(key=FIRST_RUN_KEY).created_at == first_run_at
        assert _is_live(older)
        assert _deleted_keys(s3) == [newer.asset.name]


def _attachment(workspace, user):
    """An unconfirmed attachment the cleanup is due to remove, and the path that confirms it on the web."""
    project = Project.objects.create(name="Uploads", identifier="UP", workspace=workspace)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=20)
    issue = Issue.objects.create(name="issue", project=project, workspace=workspace)
    attachment = _asset(
        workspace, project=project, issue=issue, entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT
    )
    return attachment, {"slug": workspace.slug, "project": project.id, "issue": issue.id, "pk": attachment.id}


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.usefixtures("first_run")
@pytest.mark.parametrize("cleaned_up_first", [True, False])
@pytest.mark.parametrize(
    "client, view, url",
    [
        (
            "session_client",
            "plane.app.views.issue.attachment",
            "/api/assets/v2/workspaces/{slug}/projects/{project}/issues/{issue}/attachments/{pk}/",
        ),
        (
            "api_key_client",
            "plane.api.views.issue",
            "/api/v1/workspaces/{slug}/projects/{project}/work-items/{issue}/attachments/{pk}/",
        ),
    ],
    ids=["web", "v1"],
)
def test_confirm_does_not_bring_back_a_removed_attachment(
    request, workspace, create_user, s3, client, view, url, cleaned_up_first
):
    attachment, ids = _attachment(workspace, create_user)
    saved_when_queued = []

    with (
        mock.patch(f"{view}.issue_activity") as activity,
        mock.patch(f"{view}.get_asset_object_metadata") as metadata,
        mock.patch(f"{view}.base_host", return_value="http://testserver"),
    ):
        activity.delay.side_effect = lambda **kwargs: saved_when_queued.append(
            FileAsset.objects.filter(pk=attachment.pk, is_uploaded=True).exists()
        )
        if cleaned_up_first:
            delete_unuploaded_file_asset()
        response = request.getfixturevalue(client).patch(url.format(**ids), {}, format="json")

    if cleaned_up_first:
        assert response.status_code == 404, response.content
        assert not FileAsset.all_objects.filter(pk=attachment.pk, is_uploaded=True).exists()
        assert not activity.delay.called
        assert not metadata.delay.called
        return
    assert response.status_code == 204, response.content
    # The activity is queued once the confirmation is saved
    assert saved_when_queued == [True]
    updated_at = attachment.updated_at
    attachment.refresh_from_db()
    assert attachment.updated_by == create_user
    assert attachment.updated_at > updated_at


@pytest.mark.contract
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("first_run")
def test_cleanup_that_starts_during_a_confirmation_keeps_the_attachment(workspace, create_user, session_client, s3):
    attachment, ids = _attachment(workspace, create_user)
    path = "/api/assets/v2/workspaces/{slug}/projects/{project}/issues/{issue}/attachments/{pk}/".format(**ids)
    cleanup, pid, errors = [], Queue(), []

    def run_cleanup():
        try:
            connection.ensure_connection()
            pid.put(connection.connection.info.backend_pid)
            delete_unuploaded_file_asset()
        except Exception as error:
            # A thread does not pass its exception on, so keep it for the assertion below
            errors.append(error)
        finally:
            connection.close()

    def cleanup_after_lock(execute, sql, params, many, context):
        result = execute(sql, params, many, context)
        if "FOR UPDATE" in sql and not cleanup:
            cleanup.append(Thread(target=run_cleanup, daemon=True))
            cleanup[0].start()
            backend, deadline = pid.get(timeout=10), time.monotonic() + 10
            # Go on once the cleanup waits for the row this confirmation has locked
            while True:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT cardinality(pg_blocking_pids(%s)) > 0", [backend])
                    if cursor.fetchone()[0]:
                        break
                assert cleanup[0].is_alive() and time.monotonic() < deadline, "the cleanup did not wait for the row"
                time.sleep(0.01)
        return result

    with (
        mock.patch("plane.app.views.issue.attachment.issue_activity"),
        mock.patch("plane.app.views.issue.attachment.get_asset_object_metadata"),
        mock.patch("plane.app.views.issue.attachment.base_host", return_value="http://testserver"),
        connection.execute_wrapper(cleanup_after_lock),
    ):
        response = session_client.patch(path, {}, format="json")
    cleanup[0].join(timeout=10)

    assert response.status_code == 204, response.content
    assert not cleanup[0].is_alive()
    assert errors == []
    assert FileAsset.objects.filter(pk=attachment.pk, is_uploaded=True).exists()
    assert _deleted_keys(s3) == []
