# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The daily cleanup of uploads that were never confirmed removes the stored object with its row.

An object that another row references stays, and a row stays while its object could not be removed. An attachment
confirmed while the cleanup removes it is not brought back without its object.
"""

from datetime import timedelta
from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone

from plane.bgtasks import file_asset_task
from plane.bgtasks.file_asset_task import delete_unuploaded_file_asset
from plane.db.models import FileAsset, Issue, Project, ProjectMember


def _asset(workspace, *, key=None, age_days=8, **fields):
    asset = FileAsset.objects.create(
        attributes={"name": "a.png"},
        asset=key if key is not None else f"{workspace.id}/{uuid4().hex}-a.png",
        workspace=workspace,
        **fields,
    )
    # created_at is set on insert, so backdate it afterwards
    FileAsset.all_objects.filter(pk=asset.pk).update(created_at=timezone.now() - timedelta(days=age_days))
    return asset


def _is_live(asset):
    return FileAsset.objects.filter(pk=asset.pk).exists()


@pytest.fixture
def storage():
    with mock.patch("plane.bgtasks.file_asset_task.S3Storage", create=True) as storage:
        storage.return_value.delete_files.return_value = True
        yield storage.return_value


def _deleted_keys(storage):
    return sorted(key for call in storage.delete_files.call_args_list for key in call.args[0])


@pytest.mark.unit
@pytest.mark.django_db
class TestDeleteUnuploadedFileAsset:
    def test_object_is_removed_with_its_row(self, workspace, storage):
        asset = _asset(workspace)

        delete_unuploaded_file_asset()

        assert _deleted_keys(storage) == [asset.asset.name]
        assert not _is_live(asset)

    def test_confirmed_and_recent_uploads_are_kept(self, workspace, storage):
        kept = [_asset(workspace, is_uploaded=True), _asset(workspace, age_days=6)]

        delete_unuploaded_file_asset()

        assert _deleted_keys(storage) == []
        assert all(_is_live(asset) for asset in kept)

    @pytest.mark.parametrize("deleted_at", [None, timezone.now()], ids=["live", "restorable"])
    def test_object_of_another_row_is_kept(self, workspace, storage, deleted_at):
        unconfirmed, other = _asset(workspace), _asset(workspace)
        shared = _asset(workspace, key=unconfirmed.asset.name, is_uploaded=True, deleted_at=deleted_at)

        delete_unuploaded_file_asset()

        assert _deleted_keys(storage) == [other.asset.name]
        assert not _is_live(unconfirmed)
        assert _is_live(shared) is (deleted_at is None)

    def test_row_is_kept_when_its_object_was_not_removed(self, workspace, storage):
        asset = _asset(workspace)
        storage.delete_files.return_value = False

        delete_unuploaded_file_asset()

        assert _is_live(asset)

    def test_row_without_a_key_does_not_reach_storage(self, workspace, storage):
        blank, other = _asset(workspace, key=""), _asset(workspace)

        delete_unuploaded_file_asset()

        assert _deleted_keys(storage) == [other.asset.name]
        assert not _is_live(blank)

    def test_objects_are_removed_in_batches(self, workspace, storage, monkeypatch):
        monkeypatch.setattr(file_asset_task, "BATCH_SIZE", 2, raising=False)
        assets = [_asset(workspace) for _ in range(5)]

        delete_unuploaded_file_asset()

        assert sorted(len(call.args[0]) for call in storage.delete_files.call_args_list) == [1, 2, 2]
        assert _deleted_keys(storage) == sorted(asset.asset.name for asset in assets)
        assert not any(_is_live(asset) for asset in assets)


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("cleaned_up_meanwhile", [True, False])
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
    request, workspace, create_user, storage, client, view, url, cleaned_up_meanwhile
):
    project = Project.objects.create(name="Uploads", identifier="UP", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    issue = Issue.objects.create(name="issue", project=project, workspace=workspace)
    attachment = _asset(
        workspace, project=project, issue=issue, entity_type=FileAsset.EntityTypeContext.ISSUE_ATTACHMENT
    )
    path = url.format(slug=workspace.slug, project=project.id, issue=issue.id, pk=attachment.id)

    # The activity is queued after the view has read the row and before it saves it
    with (
        mock.patch(f"{view}.issue_activity") as activity,
        mock.patch(f"{view}.get_asset_object_metadata"),
        mock.patch(f"{view}.base_host", return_value="http://testserver"),
    ):
        if cleaned_up_meanwhile:
            activity.delay.side_effect = lambda **kwargs: delete_unuploaded_file_asset()
        response = request.getfixturevalue(client).patch(path, {}, format="json")

    assert response.status_code == 204, response.content
    assert _is_live(attachment) is not cleaned_up_meanwhile
    if not cleaned_up_meanwhile:
        updated_at = attachment.updated_at
        attachment.refresh_from_db()
        assert attachment.is_uploaded is True
        assert attachment.updated_by == create_user
        assert attachment.updated_at > updated_at
