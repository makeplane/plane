# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
``POST /api/workspaces/<slug>/invitations/`` takes at most 50 emails per
request and a limited number of requests per user per hour. The ``error_code``
of a refused request tells the web app which limit was reached.
"""

from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.cache.backends.locmem import LocMemCache
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from plane.db.models import WorkspaceMember, WorkspaceMemberInvite
from plane.tests.factories import UserFactory


@pytest.fixture(autouse=True)
def local_throttle_cache(monkeypatch):
    cache = LocMemCache(f"throttle-{uuid4().hex}", {})
    monkeypatch.setattr(SimpleRateThrottle, "cache", cache)
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def send():
    with patch("plane.app.views.workspace.invite.workspace_invitation.delay") as delay:
        yield delay


def _url(workspace):
    return f"/api/workspaces/{workspace.slug}/invitations/"


def _invite(client, workspace, count=1):
    emails = [{"email": f"{uuid4().hex}@plane.so", "role": 5} for _ in range(count)]
    return client.post(_url(workspace), {"emails": emails}, format="json")


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceInvitationLimits:
    def test_fifty_emails_are_accepted(self, session_client, workspace, send):
        response = _invite(session_client, workspace, count=50)

        assert response.status_code == status.HTTP_200_OK
        assert WorkspaceMemberInvite.objects.filter(workspace=workspace).count() == 50
        assert send.call_count == 50

    def test_more_than_fifty_emails_are_refused(self, session_client, workspace, send):
        response = _invite(session_client, workspace, count=51)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error_code"] == 4801
        assert not WorkspaceMemberInvite.objects.filter(workspace=workspace).exists()
        send.assert_not_called()

    def test_requests_are_throttled_per_user(self, session_client, workspace):
        other = UserFactory()
        WorkspaceMember.objects.create(workspace=workspace, member=other, role=15)
        other_client = APIClient()
        other_client.force_authenticate(user=other)

        responses = [_invite(session_client, workspace) for _ in range(31)]

        assert [r.status_code for r in responses] == [status.HTTP_200_OK] * 30 + [status.HTTP_429_TOO_MANY_REQUESTS]
        assert responses[-1].data["error_code"] == 5900
        assert _invite(other_client, workspace).status_code == status.HTTP_200_OK
        # Reading the pending invitations does not count and is not refused
        assert session_client.get(_url(workspace)).status_code == status.HTTP_200_OK
