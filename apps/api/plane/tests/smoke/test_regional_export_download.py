# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Exercise the MinIO export path against a disposable regional S3 server.

Set PLANE_TEST_REGIONAL_S3_URL to the test endpoint, AWS_REGION to the server's
non-default region, and the usual AWS bucket and credentials to a writable test
bucket. The test deletes the export object after checking the download.
"""

import io
import json
import os
import zipfile
from urllib.parse import parse_qs, urlsplit

import boto3
import pytest
import requests
from django.urls import reverse

from plane.bgtasks.export_task import issue_export_task
from plane.db.models import ExporterHistory, Issue, Project, ProjectMember


@pytest.mark.smoke
@pytest.mark.django_db
@pytest.mark.skipif(not os.environ.get("PLANE_TEST_REGIONAL_S3_URL"), reason="requires a regional S3 test server")
def test_regional_minio_export_download(settings, session_client, workspace, create_user, monkeypatch):
    settings.USE_MINIO = True
    settings.AWS_S3_ENDPOINT_URL = os.environ["PLANE_TEST_REGIONAL_S3_URL"]
    endpoint_url = urlsplit(settings.AWS_S3_ENDPOINT_URL)
    settings.AWS_S3_CUSTOM_DOMAIN = endpoint_url.netloc
    settings.AWS_S3_URL_PROTOCOL = f"{endpoint_url.scheme}:"
    # Keep the SDK fallback distinct from Plane's configured bucket region.
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    region = settings.AWS_REGION
    assert region and region != "us-east-1", "set AWS_REGION to the test server's non-default region"

    project = Project.objects.create(name="Export", identifier="EXP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(workspace=workspace, project=project, member=create_user, role=20)
    issue = Issue(name="Regional export", workspace=workspace, project=project)
    issue.save(created_by_id=create_user.id)

    # Run the worker in this transaction so it sees the fixtures without a separate broker.
    monkeypatch.setattr(issue_export_task, "delay", issue_export_task.run)
    endpoint = reverse("export-issues", kwargs={"slug": workspace.slug})
    response = session_client.post(endpoint, {"provider": "json", "project": [str(project.id)]}, format="json")
    assert response.status_code == 200
    export = ExporterHistory.objects.get(workspace=workspace, initiated_by=create_user)
    assert export.status == "completed", export.reason

    client = boto3.client(
        "s3",
        endpoint_url=settings.AWS_S3_ENDPOINT_URL,
        region_name=region,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    )
    try:
        history = session_client.get(endpoint, {"per_page": 10, "cursor": "10:0:0"})
        assert history.status_code == 200
        (entry,) = history.json()["results"]
        assert entry["status"] == "completed"
        download = requests.get(entry["url"], timeout=10)
        assert download.status_code == 200, f"S3 returned HTTP {download.status_code}"
        scope = parse_qs(urlsplit(entry["url"]).query)["X-Amz-Credential"][0].split("/")
        assert scope[2] == region
        with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
            filename = f"{workspace.slug}-{workspace.id}.json"
            assert archive.namelist() == [filename]
            assert [row["name"] for row in json.loads(archive.read(filename))] == [issue.name]
    finally:
        client.delete_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=export.key)
