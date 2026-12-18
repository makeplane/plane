# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""With MinIO, server-side S3 calls must not follow the request's Host header."""

import pytest
from django.test import RequestFactory

from plane.settings.storage import S3Storage


@pytest.fixture
def minio_env(monkeypatch):
    monkeypatch.setenv("USE_MINIO", "1")
    monkeypatch.setenv("AWS_S3_ENDPOINT_URL", "http://plane-minio:9000")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    monkeypatch.setenv("AWS_S3_BUCKET_NAME", "uploads")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.delenv("MINIO_ENDPOINT_SSL", raising=False)


@pytest.mark.unit
class TestStorageEndpointHost:
    def test_server_calls_ignore_request_host(self, minio_env):
        request = RequestFactory().get("/", HTTP_HOST="evil.example")
        storage = S3Storage(request=request)
        assert storage.s3_client.meta.endpoint_url == "http://plane-minio:9000"

    def test_presigned_urls_still_use_request_host(self, minio_env):
        request = RequestFactory().get("/", HTTP_HOST="plane.example.com")
        storage = S3Storage(request=request)
        url = storage.generate_presigned_url("some/key")
        assert url.startswith("http://plane.example.com/uploads/some/key")

    def test_no_configured_endpoint_and_blank_region_falls_back_to_request_host(self, minio_env, monkeypatch):
        monkeypatch.delenv("AWS_S3_ENDPOINT_URL")
        monkeypatch.delenv("MINIO_ENDPOINT_URL", raising=False)
        monkeypatch.setenv("AWS_REGION", "")
        request = RequestFactory().get("/", HTTP_HOST="plane.example.com")
        storage = S3Storage(request=request)
        assert storage.s3_client.meta.endpoint_url == "http://plane.example.com"
