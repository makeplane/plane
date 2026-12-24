# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Throttle regressions for asset presign / duplicate endpoints (SECU-282/283/285)."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.cache.backends.locmem import LocMemCache
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from plane.db.models import FileAsset, User, WorkspaceMember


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
