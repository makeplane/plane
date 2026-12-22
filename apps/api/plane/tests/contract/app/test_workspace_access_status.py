# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""GET /api/workspaces/<slug>/access-status/ tells the web app which page to show."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from plane.billing.models import Plan
from plane.db.models import Workspace
from plane.tests.factories import UserFactory, WorkspaceMemberFactory

ADMIN, MEMBER = 20, 15


@pytest.fixture
def gate_on(settings):
    settings.WORKSPACE_ACCESS_GATE_ENABLED = True


def _url(workspace):
    return f"/api/workspaces/{workspace.slug}/access-status/"


def _lock(workspace):
    # A locked state needs an instance with plans (no plans means nothing is locked).
    Plan.objects.get_or_create(code="free", defaults={"name": "Free", "max_seats": 10, "is_active": True})
    Workspace.objects.filter(pk=workspace.pk).update(trial_started_at=timezone.now() - timedelta(days=20))
    workspace.refresh_from_db()
    return workspace


@pytest.mark.contract
@pytest.mark.django_db
class TestAccessStatus:
    def test_member_in_trial_sees_trial_and_end_date(self, gate_on, api_client, workspace):
        member = UserFactory()
        WorkspaceMemberFactory(workspace=workspace, member=member, role=MEMBER)
        api_client.force_authenticate(user=member)

        response = api_client.get(_url(workspace))

        assert response.status_code == status.HTTP_200_OK
        assert response.data["state"] == "trial"
        assert response.data["trial_ends_at"] is not None
        assert response.data["is_admin"] is False

    def test_admin_of_a_locked_workspace_sees_locked_and_is_admin(self, gate_on, session_client, workspace):
        _lock(workspace)

        response = session_client.get(_url(workspace))

        assert response.status_code == status.HTTP_200_OK
        assert response.data["state"] == "locked"
        assert response.data["is_admin"] is True

    def test_gate_off_reports_paid_and_no_trial_end(self, settings, session_client, workspace):
        settings.WORKSPACE_ACCESS_GATE_ENABLED = False

        response = session_client.get(_url(workspace))

        assert response.status_code == status.HTTP_200_OK
        assert response.data["state"] == "paid"
        assert response.data["trial_ends_at"] is None

    def test_non_member_gets_403_and_no_state(self, gate_on, api_client, workspace):
        outsider = UserFactory()
        api_client.force_authenticate(user=outsider)

        response = api_client.get(_url(workspace))

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert "state" not in response.data

    def test_anonymous_gets_401(self, gate_on, api_client, workspace):
        response = api_client.get(_url(workspace))

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
