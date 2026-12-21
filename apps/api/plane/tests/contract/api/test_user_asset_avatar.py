# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for avatar removal on the public REST API user asset endpoints."""

import pytest
from rest_framework import status

from plane.db.models import FileAsset

PROVIDER_AVATAR = "https://avatars.provider.example/u/1.png"


def _avatar_asset(user):
    return FileAsset.objects.create(
        attributes={"name": "image.png", "type": "image/png", "size": 1024},
        asset="image.png",
        size=1024,
        user=user,
        entity_type=FileAsset.EntityTypeContext.USER_AVATAR,
    )


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("suffix", ["", "server/"])
class TestUserAvatarDelete:
    def test_clears_provider_avatar(self, api_key_client, create_user, suffix):
        """Provider sign-up stores the asset and the provider address; deleting the avatar clears both."""
        avatar = _avatar_asset(create_user)
        create_user.avatar_asset = avatar
        create_user.avatar = PROVIDER_AVATAR
        create_user.save()

        response = api_key_client.delete(f"/api/v1/assets/user-assets/{avatar.id}/{suffix}")

        assert response.status_code == status.HTTP_204_NO_CONTENT
        create_user.refresh_from_db()
        assert create_user.avatar_asset_id is None
        assert create_user.avatar_url is None

    def test_unlinked_upload_keeps_avatar(self, api_key_client, create_user, suffix):
        """Deleting an upload that never became the avatar leaves the current picture alone."""
        current, unlinked = _avatar_asset(create_user), _avatar_asset(create_user)
        create_user.avatar_asset = current
        create_user.avatar = PROVIDER_AVATAR
        create_user.save()

        response = api_key_client.delete(f"/api/v1/assets/user-assets/{unlinked.id}/{suffix}")

        assert response.status_code == status.HTTP_204_NO_CONTENT
        create_user.refresh_from_db()
        assert create_user.avatar_asset_id == current.id
        assert create_user.avatar == PROVIDER_AVATAR
        assert FileAsset.all_objects.get(pk=unlinked.pk).is_deleted is True
