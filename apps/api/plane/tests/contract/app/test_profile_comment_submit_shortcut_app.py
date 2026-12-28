# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for the comment submit shortcut on ``users/me/profile/``."""

import pytest
from rest_framework import status

from plane.db.models import Profile

PROFILE_URL = "/api/users/me/profile/"


@pytest.fixture
def profile(create_user):
    return Profile.objects.get_or_create(user=create_user)[0]


@pytest.mark.contract
@pytest.mark.django_db
class TestCommentSubmitShortcut:
    def test_defaults_to_enter(self, session_client, profile):
        response = session_client.get(PROFILE_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data["comment_submit_shortcut"] == "enter"

    def test_patch_saves_the_shortcut(self, session_client, profile):
        response = session_client.patch(PROFILE_URL, {"comment_submit_shortcut": "mod_enter"}, format="json")

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.comment_submit_shortcut == "mod_enter"

    def test_patch_refuses_an_unknown_shortcut(self, session_client, profile):
        response = session_client.patch(PROFILE_URL, {"comment_submit_shortcut": "tab"}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        profile.refresh_from_db()
        assert profile.comment_submit_shortcut == "enter"
