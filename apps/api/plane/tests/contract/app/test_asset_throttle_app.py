# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Throttle regressions for asset presign / duplicate endpoints (SECU-282/283/285)."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.cache.backends.locmem import LocMemCache
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from plane.db.models import DeployBoard, FileAsset, Issue, Project, ProjectMember, User, WorkspaceMember


@pytest.fixture(autouse=True)
def local_throttle_cache(monkeypatch):
    cache = LocMemCache(f"throttle-{uuid4().hex}", {})
    monkeypatch.setattr(SimpleRateThrottle, "cache", cache)
    yield
    cache.clear()


def _asset(workspace, user):
    return FileAsset.objects.create(
        attributes={"name": "image.png", "type": "image/png", "size": 100},
        asset=f"{workspace.id}/{uuid4().hex}-image.png",
        size=100,
        workspace=workspace,
        created_by=user,
        entity_type=FileAsset.EntityTypeContext.ISSUE_DESCRIPTION,
        is_uploaded=True,
    )


def _duplicate(client, workspace, asset):
    url = f"/api/assets/v2/workspaces/{workspace.slug}/duplicate-assets/{asset.id}/"
    payload = {"entity_type": FileAsset.EntityTypeContext.ISSUE_DESCRIPTION}
    with patch("plane.app.views.asset.v2.S3Storage"):
        return client.post(url, payload, format="json")


@pytest.mark.contract
class TestAssetThrottles:
    def test_other_user_not_throttled_by_attacker_on_same_asset(self, session_client, workspace, create_user, db):
        asset = _asset(workspace, create_user)
        attacker = User.objects.create(email="a@plane.so", username="attacker")
        WorkspaceMember.objects.create(workspace=workspace, member=attacker, role=5)
        attacker_client = APIClient()
        attacker_client.force_authenticate(user=attacker)

        for _ in range(6):
            _duplicate(attacker_client, workspace, asset)

        assert _duplicate(session_client, workspace, asset).status_code != status.HTTP_429_TOO_MANY_REQUESTS

    def test_upload_slots_are_throttled_per_user(self, session_client, workspace):
        url = f"/api/assets/v2/workspaces/{workspace.slug}/"
        payload = {
            "name": "a.png",
            "type": "image/png",
            "size": 10,
            "entity_type": FileAsset.EntityTypeContext.WORKSPACE_LOGO,
        }
        with patch("plane.app.views.asset.v2.S3Storage") as storage:
            storage.return_value.generate_presigned_post.return_value = {}
            codes = [session_client.post(url, payload, format="json").status_code for _ in range(80)]
        assert status.HTTP_429_TOO_MANY_REQUESTS in codes

    def test_duplicates_are_throttled_per_user_across_assets(self, session_client, workspace, create_user):
        codes = [_duplicate(session_client, workspace, _asset(workspace, create_user)).status_code for _ in range(80)]
        assert status.HTTP_429_TOO_MANY_REQUESTS in codes


@pytest.fixture
def board(workspace, create_user):
    """A published project with comments enabled."""
    project = Project.objects.create(name="Uploads", identifier="UP", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return DeployBoard.objects.create(
        workspace=workspace,
        project=project,
        entity_name="project",
        entity_identifier=project.id,
        is_comments_enabled=True,
    )


@pytest.fixture
def uploads(workspace, board, monkeypatch, tmp_path):
    """Send one upload request per route: a request for an upload slot, or the file itself on the legacy routes."""
    # Keep the legacy multipart uploads off the object store; save them to the filesystem.
    monkeypatch.setattr(FileAsset._meta.get_field("asset"), "storage", FileSystemStorage(location=str(tmp_path)))
    issue = Issue.objects.create(name="issue", project=board.project, workspace=workspace)
    issue_path = f"projects/{board.project_id}/issues/{issue.id}"
    slot = {"name": "a.png", "type": "image/png", "size": 10}
    routes = {
        "issue attachment": (f"/api/assets/v2/workspaces/{workspace.slug}/{issue_path}/attachments/", slot),
        "public board": (
            f"/api/public/assets/v2/anchor/{board.anchor}/",
            {**slot, "entity_type": FileAsset.EntityTypeContext.COMMENT_DESCRIPTION},
        ),
        "legacy issue attachment": (f"/api/workspaces/{workspace.slug}/{issue_path}/issue-attachments/", None),
        "legacy workspace": (f"/api/workspaces/{workspace.slug}/file-assets/", None),
        "legacy user": ("/api/users/file-assets/", None),
    }

    def upload(client, route):
        url, body = routes[route]
        if body:
            return client.post(url, body, format="json")
        file = SimpleUploadedFile("a.png", b"xyz", content_type="image/png")
        return client.post(url, {"asset": file}, format="multipart")

    with (
        patch("plane.app.views.issue.attachment.S3Storage") as app_storage,
        patch("plane.space.views.asset.S3Storage") as space_storage,
        patch("plane.app.views.issue.attachment.issue_activity"),
        patch("plane.app.views.issue.attachment.base_host", return_value="http://testserver"),
    ):
        app_storage.return_value.generate_presigned_post.return_value = {}
        space_storage.return_value.generate_presigned_post.return_value = {}
        yield upload


@pytest.mark.contract
class TestUploadThrottles:
    @pytest.mark.parametrize(
        "route",
        ["issue attachment", "public board", "legacy issue attachment", "legacy workspace", "legacy user"],
    )
    def test_uploads_are_throttled_per_user(self, session_client, uploads, monkeypatch, route):
        monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "asset_user", "2/minute")

        codes = [uploads(session_client, route).status_code for _ in range(3)]

        assert codes[0] == codes[1] in (status.HTTP_200_OK, status.HTTP_201_CREATED)
        assert codes[2] == status.HTTP_429_TOO_MANY_REQUESTS

    def test_public_board_files_keep_the_anonymous_limit(self, api_client, board, monkeypatch):
        monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "anon", "2/minute")
        url = f"/api/public/assets/v2/anchor/{board.anchor}/{uuid4()}/"

        assert [api_client.get(url).status_code for _ in range(3)] == [404, 404, 429]

    def test_public_board_files_count_one_ipv6_network_as_one_client(self, api_client, board, monkeypatch, settings):
        settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
        monkeypatch.setitem(SimpleRateThrottle.THROTTLE_RATES, "anon", "1/minute")
        url = f"/api/public/assets/v2/anchor/{board.anchor}/{uuid4()}/"
        addresses = ["2001:db8:0:1::1", "2001:db8:0:1:ffff::9", "2001:db8:0:2::1"]

        assert [api_client.get(url, HTTP_X_FORWARDED_FOR=ip).status_code for ip in addresses] == [404, 429, 404]

    @pytest.mark.parametrize("route", ["legacy issue attachment", "legacy workspace", "legacy user"])
    def test_a_file_stored_by_the_request_is_marked_uploaded(self, session_client, uploads, route):
        """The cleanup of unconfirmed uploads removes the objects of rows that are not marked uploaded."""
        response = uploads(session_client, route)

        assert response.status_code == status.HTTP_201_CREATED, response.content
        asset = FileAsset.objects.get(pk=response.data["id"])
        assert asset.is_uploaded is True
        assert asset.size == 3
