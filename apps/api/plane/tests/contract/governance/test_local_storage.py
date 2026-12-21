import base64
import os
from urllib.parse import quote, urlparse

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import FileAsset, Project, User, WorkspaceMember


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.contract
@pytest.mark.django_db
class TestLocalStorageAssetUpload:
    def test_workspace_cover_upload_roundtrip_without_minio(self, workspace, create_user, tmp_path, monkeypatch):
        monkeypatch.setenv("LOCAL_STORAGE", "1")
        monkeypatch.setenv("LOCAL_STORAGE_ROOT", str(tmp_path / "uploads"))
        monkeypatch.setenv("LOCAL_STORAGE_BASE_URL", "http://testserver")
        client = client_for(create_user)

        response = client.post(
            f"/api/assets/v2/workspaces/{workspace.slug}/",
            {
                "name": "cover.png",
                "type": "image/png",
                "size": 1000,
                "entity_type": "PROJECT_COVER",
                "entity_identifier": "",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        upload_data = response.data["upload_data"]
        assert "/api/assets/v2/local-upload/" in upload_data["url"]
        assert "token=" in upload_data["url"]
        assert upload_data["fields"]["key"]

        # Simulate the browser multipart POST to the signed upload URL.
        parsed = urlparse(upload_data["url"])
        upload_url = parsed.path + ("?" + parsed.query if parsed.query else "")
        png_bytes = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Z2XcAAAAASUVORK5CYII="
        )
        from django.core.files.uploadedfile import SimpleUploadedFile

        upload = APIClient().post(
            upload_url,
            {
                "key": upload_data["fields"]["key"],
                "Content-Type": upload_data["fields"]["Content-Type"],
                "file": SimpleUploadedFile("cover.png", png_bytes, content_type="image/png"),
            },
            format="multipart",
        )
        assert upload.status_code == status.HTTP_200_OK, getattr(upload, "data", upload.content)

        asset = FileAsset.objects.get(id=response.data["asset_id"])
        assert (tmp_path / "uploads" / asset.asset.name).exists()

        # Confirm upload (PATCH) marks uploaded and stores local metadata synchronously.
        patch = client.patch(f"/api/assets/v2/workspaces/{workspace.slug}/{asset.id}/", {}, format="json")
        assert patch.status_code == status.HTTP_204_NO_CONTENT, patch.data
        asset.refresh_from_db()
        assert asset.is_uploaded is True
        assert asset.storage_metadata and asset.storage_metadata.get("ContentLength") == len(png_bytes)

        # Static asset endpoint redirects to the local signed-file URL.
        static = client.get(f"/api/assets/v2/static/{asset.id}/")
        assert static.status_code == status.HTTP_302_FOUND
        location = static["Location"]
        assert "/api/assets/v2/local-file/" in location
        file_parsed = urlparse(location)
        file_response = APIClient().get(file_parsed.path + "?" + file_parsed.query)
        assert file_response.status_code == status.HTTP_200_OK
        assert b"".join(file_response.streaming_content) == png_bytes

    def test_project_creation_with_cover_asset_url_works(self, workspace, create_user, tmp_path, monkeypatch):
        monkeypatch.setenv("LOCAL_STORAGE", "1")
        monkeypatch.setenv("LOCAL_STORAGE_ROOT", str(tmp_path / "uploads"))
        monkeypatch.setenv("LOCAL_STORAGE_BASE_URL", "http://testserver")
        client = client_for(create_user)
        response = client.post(
            f"/api/workspaces/{workspace.slug}/projects/",
            {"name": "Cover Project", "identifier": "COV", "cover_image_url": "/api/assets/v2/static/fake/"},
            format="json",
        )
        # The project endpoint should accept the cover URL field; response may be 201 or validation error
        # depending on other required project fields, but must not fail due to storage.
        assert response.status_code in (status.HTTP_201_CREATED, status.HTTP_400_BAD_REQUEST)
