# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import uuid

import pytest
from plane.db.models import Project, ProjectMember, Issue, FileAsset
from unittest.mock import patch, MagicMock
from plane.bgtasks.copy_s3_object import (
    extract_asset_ids,
    copy_s3_objects_of_description_and_assets,
    copy_assets,
    sync_with_external_service,
)
import base64


@pytest.mark.unit
class TestCopyS3Objects:
    """Test the copy_s3_objects_of_description_and_assets function"""

    @pytest.fixture
    def project(self, create_user, workspace):
        project = Project.objects.create(name="Test Project", identifier="test-project", workspace=workspace)

        ProjectMember.objects.create(project=project, member=create_user, role=20)
        return project

    @pytest.fixture
    def issue(self, workspace, project):
        return Issue.objects.create(
            name="Test Issue",
            workspace=workspace,
            project_id=project.id,
            description_html='<div><image-component src="35e8b958-6ee5-43ce-ae56-fb0e776f421e"></image-component><image-component src="97988198-274f-4dfe-aa7a-4c0ffc684214"></image-component></div>',  # noqa: E501
        )

    @pytest.fixture
    def file_asset(self, workspace, project, issue):
        return FileAsset.objects.create(
            issue=issue,
            workspace=workspace,
            project=project,
            asset="workspace1/test-asset-1.jpg",
            attributes={
                "name": "test-asset-1.jpg",
                "size": 100,
                "type": "image/jpeg",
            },
            id="35e8b958-6ee5-43ce-ae56-fb0e776f421e",
            entity_type="ISSUE_DESCRIPTION",
        )

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_copy_s3_objects_of_description_and_assets(
        self, mock_s3_storage, create_user, workspace, project, issue, file_asset
    ):
        FileAsset.objects.create(
            issue=issue,
            workspace=workspace,
            project=project,
            asset="workspace1/test-asset-2.pdf",
            attributes={
                "name": "test-asset-2.pdf",
                "size": 100,
                "type": "application/pdf",
            },
            id="97988198-274f-4dfe-aa7a-4c0ffc684214",
            entity_type="ISSUE_DESCRIPTION",
        )

        issue.save()

        # Set up mock S3 storage
        mock_storage_instance = MagicMock()
        mock_s3_storage.return_value = mock_storage_instance

        # Mock the external service call to avoid actual HTTP requests
        with patch("plane.bgtasks.copy_s3_object.sync_with_external_service") as mock_sync:
            mock_sync.return_value = {
                "description": "test description",
                "description_binary": base64.b64encode(b"test binary").decode(),
                "description_json": {"type": "doc", "content": []},
            }

            # Call the actual function (not .delay())
            copy_s3_objects_of_description_and_assets("ISSUE", issue.id, project.id, "test-workspace", create_user.id)

        # Assert that copy_object was called for each asset
        assert mock_storage_instance.copy_object.call_count == 2

        # Get the updated issue and its new assets
        updated_issue = Issue.objects.get(id=issue.id)
        new_assets = FileAsset.objects.filter(
            issue=updated_issue,
            entity_type="ISSUE_DESCRIPTION",
        )

        # Verify new assets were created
        assert new_assets.count() == 4  # 2 original + 2 copied

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_copy_assets_successful(self, mock_s3_storage, create_user, workspace, project, issue, file_asset):
        """Test successful copying of assets"""
        # Arrange
        mock_storage_instance = MagicMock()
        mock_s3_storage.return_value = mock_storage_instance

        # Act
        result = copy_assets(
            entity=issue,
            entity_identifier=issue.id,
            project_id=project.id,
            asset_ids=[file_asset.id],
            user_id=create_user.id,
        )

        # Assert
        # Verify S3 copy was called
        mock_storage_instance.copy_object.assert_called_once()

        # Verify new asset was created
        assert len(result) == 1
        new_asset_id = result[0]["new_asset_id"]
        new_asset = FileAsset.objects.get(id=new_asset_id)

        # Verify asset properties were copied correctly
        assert new_asset.workspace == workspace
        assert new_asset.project_id == project.id
        assert new_asset.entity_type == file_asset.entity_type
        assert new_asset.attributes == file_asset.attributes
        assert new_asset.size == file_asset.size
        assert new_asset.is_uploaded is True

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_copy_assets_empty_asset_ids(self, mock_s3_storage, create_user, workspace, project, issue):
        """Test copying with empty asset_ids list"""
        # Arrange
        mock_storage_instance = MagicMock()
        mock_s3_storage.return_value = mock_storage_instance

        # Act
        result = copy_assets(
            entity=issue,
            entity_identifier=issue.id,
            project_id=project.id,
            asset_ids=[],
            user_id=create_user.id,
        )

        # Assert
        assert result == []
        mock_storage_instance.copy_object.assert_not_called()

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_copy_assets_nonexistent_asset(self, mock_s3_storage, create_user, workspace, project, issue):
        """Test copying with non-existent asset ID"""
        # Arrange
        mock_storage_instance = MagicMock()
        mock_s3_storage.return_value = mock_storage_instance
        non_existent_id = "00000000-0000-0000-0000-000000000000"

        # Act
        result = copy_assets(
            entity=issue,
            entity_identifier=issue.id,
            project_id=project.id,
            asset_ids=[non_existent_id],
            user_id=create_user.id,
        )

        # Assert
        assert result == []
        mock_storage_instance.copy_object.assert_not_called()


@pytest.mark.unit
def test_extract_asset_ids_skips_external_urls():
    """External image srcs used to reach ``FileAsset.objects.filter(id__in=...)`` and
    raise "is not a valid UUID", aborting the whole asset copy on page duplicate."""
    asset_id = str(uuid.uuid4())
    html = (
        f'<image-component src="{asset_id}"></image-component>'
        '<image-component src="https://media.docs.plane.so/seed_assets/31.png"></image-component>'
        "<image-component></image-component>"
    )

    assert extract_asset_ids(html, "image-component") == [asset_id]


@pytest.mark.unit
def test_sync_with_external_service_sends_the_live_server_secret(settings):
    settings.LIVE_URL = "http://live:3000/live/"
    settings.LIVE_SERVER_SECRET_KEY = "shared-secret"
    with patch("plane.bgtasks.copy_s3_object.requests.post") as mock_post:
        mock_post.return_value = MagicMock(status_code=200, json=lambda: {"description_binary": "x"})

        assert sync_with_external_service("PAGE", "<p>hi</p>") == {"description_binary": "x"}

    _, kwargs = mock_post.call_args
    assert kwargs["headers"] == {"live-server-secret-key": "shared-secret"}
    assert kwargs["timeout"]


@pytest.mark.unit
class TestCopyS3ObjectsConcurrentEdits:
    """Regression tests for concurrent edits during copy_s3_objects_of_description_and_assets (issue #10946)."""

    @pytest.fixture
    def project(self, create_user, workspace):
        project = Project.objects.create(name="Concurrent Project", identifier="CONC", workspace=workspace)
        ProjectMember.objects.create(project=project, member=create_user, role=20)
        return project

    def _create_page_with_assets(self, workspace, project, user, asset_ids):
        from plane.db.models import Page, ProjectPage

        html = "<p>Initial text</p>" + "".join(f'<image-component src="{aid}"></image-component>' for aid in asset_ids)
        page = Page.objects.create(
            name="Original Copy",
            workspace=workspace,
            owned_by=user,
            created_by=user,
            updated_by=user,
            description_html=html,
            description_binary=None,
        )
        Page.objects.filter(pk=page.id).update(created_by=user, updated_by=user)
        page.refresh_from_db()
        ProjectPage.objects.create(
            workspace=workspace,
            project=project,
            page=page,
            created_by=user,
            updated_by=user,
        )
        for idx, aid in enumerate(asset_ids):
            FileAsset.objects.create(
                id=aid,
                page=page,
                workspace=workspace,
                project=project,
                asset=f"workspace1/page-asset-{idx}.png",
                attributes={"name": f"page-asset-{idx}.png", "size": 128, "type": "image/png"},
                entity_type=FileAsset.EntityTypeContext.PAGE_DESCRIPTION,
            )
        return page

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_concurrent_page_metadata_edits_preserved_during_asset_copy_and_sync(
        self, mock_s3_storage, create_user, workspace, project
    ):
        from datetime import date
        from plane.db.models import Page

        asset1 = str(uuid.uuid4())
        asset2 = str(uuid.uuid4())
        page = self._create_page_with_assets(workspace, project, create_user, [asset1, asset2])

        copy_calls = {"count": 0}

        def copy_side_effect(*args, **kwargs):
            copy_calls["count"] += 1
            if copy_calls["count"] == 1:
                Page.objects.filter(pk=page.id).update(
                    name="Renamed During Copy",
                    access=Page.PRIVATE_ACCESS,
                    is_locked=True,
                )

        mock_storage = MagicMock()
        mock_storage.copy_object.side_effect = copy_side_effect
        mock_s3_storage.return_value = mock_storage

        expected_binary = b"converted-page-binary"
        expected_json = {"type": "doc", "content": [{"type": "paragraph"}]}

        def sync_side_effect(entity_name, html):
            Page.objects.filter(pk=page.id).update(
                name="Renamed During Sync",
                archived_at=date(2026, 12, 28),
            )
            return {
                "description_json": expected_json,
                "description_binary": base64.b64encode(expected_binary).decode(),
            }

        with patch("plane.bgtasks.copy_s3_object.sync_with_external_service", side_effect=sync_side_effect):
            copy_s3_objects_of_description_and_assets("PAGE", page.id, project.id, workspace.slug, create_user.id)

        page.refresh_from_db()
        assert page.name == "Renamed During Sync"
        assert page.access == Page.PRIVATE_ACCESS
        assert page.is_locked is True
        assert page.archived_at == date(2026, 12, 28)
        assert page.created_by_id == create_user.id
        assert asset1 not in page.description_html
        assert asset2 not in page.description_html
        assert len(extract_asset_ids(page.description_html, "image-component")) == 2
        assert page.description_json == expected_json
        assert bytes(page.description_binary) == expected_binary

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_concurrent_text_edit_during_asset_copy_is_preserved(
        self, mock_s3_storage, create_user, workspace, project
    ):
        from plane.db.models import Page

        asset1 = str(uuid.uuid4())
        page = self._create_page_with_assets(workspace, project, create_user, [asset1])

        def copy_side_effect(*args, **kwargs):
            Page.objects.filter(pk=page.id).update(
                description_html=(
                    f'<p>User edited text during copy</p><image-component src="{asset1}"></image-component>'
                )
            )

        mock_storage = MagicMock()
        mock_storage.copy_object.side_effect = copy_side_effect
        mock_s3_storage.return_value = mock_storage

        seen_html = []

        def sync_side_effect(entity_name, html):
            seen_html.append(html)
            return {
                "description_json": {
                    "type": "doc",
                    "content": [{"type": "text", "text": "User edited text during copy"}],
                },
                "description_binary": base64.b64encode(b"fresh-binary").decode(),
            }

        with patch("plane.bgtasks.copy_s3_object.sync_with_external_service", side_effect=sync_side_effect):
            copy_s3_objects_of_description_and_assets("PAGE", page.id, project.id, workspace.slug, create_user.id)

        page.refresh_from_db()
        assert "User edited text during copy" in page.description_html
        assert "User edited text during copy" in (page.description_stripped or "")
        assert asset1 not in page.description_html
        new_ids = extract_asset_ids(page.description_html, "image-component")
        assert len(new_ids) == 1
        assert seen_html and "User edited text during copy" in seen_html[0]
        assert new_ids[0] in seen_html[0]

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_concurrent_text_edit_during_external_sync_preserves_edit_and_re_syncs(
        self, mock_s3_storage, create_user, workspace, project
    ):
        from plane.db.models import Page

        asset1 = str(uuid.uuid4())
        page = self._create_page_with_assets(workspace, project, create_user, [asset1])
        mock_s3_storage.return_value = MagicMock()

        sync_calls = []

        def sync_side_effect(entity_name, html):
            sync_calls.append(html)
            if len(sync_calls) == 1:
                Page.objects.filter(pk=page.id).update(
                    description_html=(
                        f'<p>Edited while live server was slow</p><image-component src="{asset1}"></image-component>'
                    )
                )
                return {
                    "description_json": {"type": "doc", "content": [{"type": "text", "text": "STALE"}]},
                    "description_binary": base64.b64encode(b"stale-binary").decode(),
                }
            return {
                "description_json": {
                    "type": "doc",
                    "content": [{"type": "text", "text": "Edited while live server was slow"}],
                },
                "description_binary": base64.b64encode(b"updated-binary").decode(),
            }

        with patch("plane.bgtasks.copy_s3_object.sync_with_external_service", side_effect=sync_side_effect):
            copy_s3_objects_of_description_and_assets("PAGE", page.id, project.id, workspace.slug, create_user.id)

        page.refresh_from_db()
        assert len(sync_calls) == 2
        assert "Edited while live server was slow" in page.description_html
        assert asset1 not in page.description_html
        assert page.description_json["content"][0]["text"] == "Edited while live server was slow"
        assert bytes(page.description_binary) == b"updated-binary"

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_concurrent_live_binary_edit_during_sync_not_overwritten_and_swaps_asset_id(
        self, mock_s3_storage, create_user, workspace, project
    ):
        from plane.db.models import Page

        asset1 = str(uuid.uuid4())
        page = self._create_page_with_assets(workspace, project, create_user, [asset1])
        mock_s3_storage.return_value = MagicMock()

        live_binary = b"\x01\x02live-yjs-prefix-" + asset1.encode("ascii") + b"-live-yjs-text"

        def sync_side_effect(entity_name, html):
            Page.objects.filter(pk=page.id).update(
                description_html=f'<p>Live tab edit</p><image-component src="{asset1}"></image-component>',
                description_json={
                    "type": "doc",
                    "content": [
                        {"type": "paragraph", "content": [{"type": "text", "text": "Live tab edit"}]},
                        {"type": "imageComponent", "attrs": {"src": asset1}},
                    ],
                },
                description_binary=live_binary,
            )
            return {
                "description_json": {"type": "doc", "content": [{"type": "text", "text": "STALE"}]},
                "description_binary": base64.b64encode(b"fresh-yjs-doc-would-double-text").decode(),
            }

        with patch("plane.bgtasks.copy_s3_object.sync_with_external_service", side_effect=sync_side_effect):
            copy_s3_objects_of_description_and_assets("PAGE", page.id, project.id, workspace.slug, create_user.id)

        page.refresh_from_db()
        new_ids = extract_asset_ids(page.description_html, "image-component")
        assert len(new_ids) == 1
        new_id = new_ids[0]
        assert new_id != asset1
        assert "Live tab edit" in page.description_html
        assert page.description_json["content"][0]["content"][0]["text"] == "Live tab edit"
        assert page.description_json["content"][1]["attrs"]["src"] == new_id
        assert bytes(page.description_binary) == (
            b"\x01\x02live-yjs-prefix-" + new_id.encode("ascii") + b"-live-yjs-text"
        )

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_concurrent_json_only_edit_during_external_sync_is_preserved(
        self, mock_s3_storage, create_user, workspace, project
    ):
        from plane.db.models import Page

        asset1 = str(uuid.uuid4())
        page = self._create_page_with_assets(workspace, project, create_user, [asset1])
        mock_s3_storage.return_value = MagicMock()

        sync_calls = []

        def sync_side_effect(entity_name, html):
            sync_calls.append(html)
            Page.objects.filter(pk=page.id).update(
                description_json={
                    "type": "doc",
                    "content": [
                        {"type": "paragraph", "content": [{"type": "text", "text": "JSON-only edit during sync"}]},
                        {"type": "imageComponent", "attrs": {"src": asset1}},
                    ],
                }
            )
            return {
                "description_json": {"type": "doc", "content": [{"type": "text", "text": "STALE"}]},
                "description_binary": base64.b64encode(b"stale-binary").decode(),
            }

        with patch("plane.bgtasks.copy_s3_object.sync_with_external_service", side_effect=sync_side_effect):
            copy_s3_objects_of_description_and_assets("PAGE", page.id, project.id, workspace.slug, create_user.id)

        page.refresh_from_db()
        new_ids = extract_asset_ids(page.description_html, "image-component")
        assert len(new_ids) == 1
        new_id = new_ids[0]
        assert new_id != asset1
        assert len(sync_calls) == 1
        assert page.description_json["content"][0]["content"][0]["text"] == "JSON-only edit during sync"
        assert page.description_json["content"][1]["attrs"]["src"] == new_id
        assert page.description_binary is None

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_non_string_src_in_description_json_is_skipped_without_aborting(
        self, mock_s3_storage, create_user, workspace, project
    ):
        from plane.db.models import Page

        asset1 = str(uuid.uuid4())
        page = self._create_page_with_assets(workspace, project, create_user, [asset1])
        Page.objects.filter(pk=page.id).update(
            description_json={
                "type": "doc",
                "content": [
                    {"type": "imageComponent", "attrs": {"src": []}},
                    {"type": "imageComponent", "attrs": {"src": {"url": "bad"}}},
                    {"type": "imageComponent", "attrs": {"src": asset1}},
                ],
            }
        )
        mock_s3_storage.return_value = MagicMock()

        with (
            patch("plane.bgtasks.copy_s3_object.sync_with_external_service", return_value={}),
            patch("plane.bgtasks.copy_s3_object.log_exception") as mock_log,
        ):
            copy_s3_objects_of_description_and_assets("PAGE", page.id, project.id, workspace.slug, create_user.id)

        mock_log.assert_not_called()
        page.refresh_from_db()
        new_ids = extract_asset_ids(page.description_html, "image-component")
        assert len(new_ids) == 1
        new_id = new_ids[0]
        assert new_id != asset1
        assert page.description_json["content"][0]["attrs"]["src"] == []
        assert page.description_json["content"][1]["attrs"]["src"] == {"url": "bad"}
        assert page.description_json["content"][2]["attrs"]["src"] == new_id

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_concurrent_html_and_json_edit_during_sync_preserves_json_edit(
        self, mock_s3_storage, create_user, workspace, project
    ):
        from plane.db.models import Page

        asset1 = str(uuid.uuid4())
        page = self._create_page_with_assets(workspace, project, create_user, [asset1])
        mock_s3_storage.return_value = MagicMock()

        sync_calls = []

        def sync_side_effect(entity_name, html):
            sync_calls.append(html)
            if len(sync_calls) == 1:
                Page.objects.filter(pk=page.id).update(
                    description_html=(
                        f'<p>HTML edit during sync</p><image-component src="{asset1}"></image-component>'
                    ),
                    description_json={
                        "type": "doc",
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [{"type": "text", "text": "Client JSON edit during sync"}],
                            },
                            {"type": "imageComponent", "attrs": {"src": asset1}},
                        ],
                    },
                )
                return {
                    "description_json": {"type": "doc", "content": [{"type": "text", "text": "STALE_1"}]},
                    "description_binary": base64.b64encode(b"stale-binary-1").decode(),
                }
            return {
                "description_json": {"type": "doc", "content": [{"type": "text", "text": "CONVERTED_FROM_HTML"}]},
                "description_binary": base64.b64encode(b"html-derived-binary").decode(),
            }

        with patch("plane.bgtasks.copy_s3_object.sync_with_external_service", side_effect=sync_side_effect):
            copy_s3_objects_of_description_and_assets("PAGE", page.id, project.id, workspace.slug, create_user.id)

        page.refresh_from_db()
        new_ids = extract_asset_ids(page.description_html, "image-component")
        assert len(new_ids) == 1
        new_id = new_ids[0]
        assert new_id != asset1
        assert len(sync_calls) == 1
        assert "HTML edit during sync" in page.description_html
        assert page.description_json["content"][0]["content"][0]["text"] == "Client JSON edit during sync"
        assert page.description_json["content"][1]["attrs"]["src"] == new_id
        assert page.description_binary is None

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_deleted_page_during_sync_exits_cleanly(self, mock_s3_storage, create_user, workspace, project):
        from django.utils import timezone
        from plane.db.models import Page

        asset1 = str(uuid.uuid4())
        page = self._create_page_with_assets(workspace, project, create_user, [asset1])
        mock_s3_storage.return_value = MagicMock()

        def sync_side_effect(entity_name, html):
            Page.objects.filter(pk=page.id).update(deleted_at=timezone.now())
            return {
                "description_json": {"type": "doc", "content": []},
                "description_binary": base64.b64encode(b"binary").decode(),
            }

        with (
            patch("plane.bgtasks.copy_s3_object.sync_with_external_service", side_effect=sync_side_effect),
            patch("plane.bgtasks.copy_s3_object.log_exception") as mock_log,
        ):
            copy_s3_objects_of_description_and_assets("PAGE", page.id, project.id, workspace.slug, create_user.id)

        mock_log.assert_not_called()
        deleted_page = Page.all_objects.get(pk=page.id)
        assert deleted_page.deleted_at is not None
        assert deleted_page.description_binary is None

    @pytest.mark.django_db
    @patch("plane.bgtasks.copy_s3_object.S3Storage")
    def test_concurrent_issue_edit_preserved_during_sync(self, mock_s3_storage, create_user, workspace, project):
        asset1 = str(uuid.uuid4())
        issue = Issue.objects.create(
            name="Original Issue",
            priority="low",
            workspace=workspace,
            project_id=project.id,
            description_html=f'<p>Issue body</p><image-component src="{asset1}"></image-component>',
        )
        FileAsset.objects.create(
            id=asset1,
            issue=issue,
            workspace=workspace,
            project=project,
            asset="workspace1/issue-asset.png",
            attributes={"name": "issue-asset.png", "size": 64, "type": "image/png"},
            entity_type=FileAsset.EntityTypeContext.ISSUE_DESCRIPTION,
        )
        mock_s3_storage.return_value = MagicMock()

        def sync_side_effect(entity_name, html):
            Issue.objects.filter(pk=issue.id).update(name="Renamed Issue", priority="urgent")
            return {
                "description_json": {"type": "doc", "content": []},
                "description_binary": base64.b64encode(b"issue-binary").decode(),
            }

        with patch("plane.bgtasks.copy_s3_object.sync_with_external_service", side_effect=sync_side_effect):
            copy_s3_objects_of_description_and_assets("ISSUE", issue.id, project.id, workspace.slug, create_user.id)

        issue.refresh_from_db()
        assert issue.name == "Renamed Issue"
        assert issue.priority == "urgent"
        assert asset1 not in issue.description_html
        assert bytes(issue.description_binary) == b"issue-binary"
