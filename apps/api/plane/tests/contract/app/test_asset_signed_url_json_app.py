# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the ``redirect=false`` option of the asset GET endpoints.

A web app whose API is on another origin can't follow the redirect to storage
with credentials, so it asks for the signed URL as JSON and fetches it itself.
The option must keep the same access checks as the redirect.
"""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import FileAsset, Project, ProjectMember, User, WorkspaceMember

S3_STORAGE_PATH = "plane.app.views.asset.v2.S3Storage"
SIGNED_URL = "https://signed.example/image.png"


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Test Project", identifier="TP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def page_image(db, workspace, project, create_user):
    """An uploaded image in a page description."""
    return FileAsset.objects.create(
        attributes={"name": "image.png", "type": "image/png", "size": 256},
        asset=f"{workspace.id}/image.png",
        size=256,
        workspace=workspace,
        project=project,
        created_by=create_user,
        entity_type=FileAsset.EntityTypeContext.PAGE_DESCRIPTION,
        is_uploaded=True,
        storage_metadata={"size": 256},
    )


@pytest.fixture
def outsider_client(db, workspace):
    """A workspace member who is not in ``project``."""
    unique_id = uuid4().hex[:8]
    user = User.objects.create(email=f"outsider-{unique_id}@plane.so", username=f"outsider_{unique_id}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def project_asset_url(workspace, asset):
    return f"/api/assets/v2/workspaces/{workspace.slug}/projects/{asset.project_id}/{asset.id}/"


def workspace_asset_url(workspace, asset):
    return f"/api/assets/v2/workspaces/{workspace.slug}/{asset.id}/"


@pytest.mark.contract
class TestAssetSignedUrlJson:
    @pytest.mark.django_db
    @pytest.mark.parametrize("url_for", [project_asset_url, workspace_asset_url])
    def test_redirect_false_returns_signed_url(self, session_client, workspace, page_image, url_for):
        with mock.patch(S3_STORAGE_PATH) as mock_storage:
            mock_storage.return_value.generate_presigned_url.return_value = SIGNED_URL
            response = session_client.get(url_for(workspace, page_image), {"redirect": "false"})

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {"url": SIGNED_URL}

    @pytest.mark.django_db
    @pytest.mark.parametrize("url_for", [project_asset_url, workspace_asset_url])
    def test_default_still_redirects(self, session_client, workspace, page_image, url_for):
        with mock.patch(S3_STORAGE_PATH) as mock_storage:
            mock_storage.return_value.generate_presigned_url.return_value = SIGNED_URL
            response = session_client.get(url_for(workspace, page_image))

        assert response.status_code == status.HTTP_302_FOUND
        assert response["Location"] == SIGNED_URL

    @pytest.mark.django_db
    @pytest.mark.parametrize("url_for", [project_asset_url, workspace_asset_url])
    def test_redirect_false_errors_when_signing_fails(self, session_client, workspace, page_image, url_for):
        with mock.patch(S3_STORAGE_PATH) as mock_storage:
            mock_storage.return_value.generate_presigned_url.return_value = None
            response = session_client.get(url_for(workspace, page_image), {"redirect": "false"})

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert "url" not in response.json()

    @pytest.mark.django_db
    def test_redirect_false_denied_for_non_project_member(self, outsider_client, workspace, page_image):
        with mock.patch(S3_STORAGE_PATH) as mock_storage:
            mock_storage.return_value.generate_presigned_url.return_value = SIGNED_URL
            response = outsider_client.get(workspace_asset_url(workspace, page_image), {"redirect": "false"})

        assert response.status_code == status.HTTP_403_FORBIDDEN
        mock_storage.return_value.generate_presigned_url.assert_not_called()

    @pytest.mark.django_db
    def test_redirect_false_not_found_when_not_uploaded(self, session_client, workspace, page_image):
        page_image.is_uploaded = False
        page_image.save(update_fields=["is_uploaded"])

        with mock.patch(S3_STORAGE_PATH) as mock_storage:
            response = session_client.get(project_asset_url(workspace, page_image), {"redirect": "false"})

        assert response.status_code == status.HTTP_404_NOT_FOUND
        mock_storage.return_value.generate_presigned_url.assert_not_called()
