# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The workspace access gate refuses a locked workspace in the base API views."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from plane.app.permissions.workspace_access import workspace_access_refusal
from plane.billing.models import Plan
from plane.db.models import Workspace


@pytest.fixture
def gate_on(settings):
    settings.WORKSPACE_ACCESS_GATE_ENABLED = True


def _url(workspace):
    return f"/api/workspaces/{workspace.slug}/access/effective/"


def _lock(workspace):
    # A locked state needs an instance with plans (no plans means nothing is locked).
    Plan.objects.get_or_create(code="free", defaults={"name": "Free", "max_seats": 10, "is_active": True})
    Workspace.objects.filter(pk=workspace.pk).update(trial_started_at=timezone.now() - timedelta(days=20))
    workspace.refresh_from_db()
    return workspace


@pytest.mark.contract
@pytest.mark.django_db
class TestLockedWorkspaceRefusal:
    def test_locked_member_get_is_refused_with_error_code(self, gate_on, session_client, workspace):
        _lock(workspace)

        response = session_client.get(_url(workspace))

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.data["error_code"] == "workspace_locked"
        assert isinstance(response.data["error"], str) and response.data["error"]

    def test_locked_post_is_refused_too(self, gate_on, session_client, workspace):
        _lock(workspace)

        response = session_client.post(_url(workspace), {}, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.data["error_code"] == "workspace_locked"

    def test_same_request_in_trial_is_allowed(self, gate_on, session_client, workspace):
        response = session_client.get(_url(workspace))

        assert response.status_code == status.HTTP_200_OK

    def test_gate_off_never_refuses_a_locked_workspace(self, settings, session_client, workspace):
        settings.WORKSPACE_ACCESS_GATE_ENABLED = False
        _lock(workspace)

        response = session_client.get(_url(workspace))

        assert response.status_code == status.HTTP_200_OK

    def test_anonymous_request_to_locked_workspace_is_401_not_403(self, gate_on, api_client, workspace):
        # Review Focus 3: authentication runs before the access check.
        _lock(workspace)

        response = api_client.get(_url(workspace))

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_unknown_slug_is_not_a_server_error(self, gate_on, session_client, workspace):
        # Review Focus 4: a slug that matches no workspace must not turn into a 500.
        response = session_client.get("/api/workspaces/no-such-workspace-slug/access/effective/")

        assert response.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND)
        assert response.data.get("error_code") != "workspace_locked"


@pytest.mark.unit
@pytest.mark.django_db
class TestRefusalRules:
    class _View:
        workspace_access_exempt = False

    class _ExemptView:
        workspace_access_exempt = True

    def test_exempt_view_is_never_refused(self, settings, workspace):
        settings.WORKSPACE_ACCESS_GATE_ENABLED = True
        _lock(workspace)

        assert workspace_access_refusal(self._ExemptView(), None, {"slug": workspace.slug}) is None

    def test_url_without_a_workspace_is_not_refused(self, settings):
        settings.WORKSPACE_ACCESS_GATE_ENABLED = True

        assert workspace_access_refusal(self._View(), None, {}) is None

    def test_unknown_slug_is_not_refused(self, settings):
        settings.WORKSPACE_ACCESS_GATE_ENABLED = True

        assert workspace_access_refusal(self._View(), None, {"slug": "missing-slug"}) is None

    def test_workspace_slug_kwarg_is_checked(self, settings, workspace):
        settings.WORKSPACE_ACCESS_GATE_ENABLED = True
        _lock(workspace)

        assert workspace_access_refusal(self._View(), None, {"workspace_slug": workspace.slug}) is not None


@pytest.mark.contract
@pytest.mark.django_db
class TestPublicApiLockout:
    # The public API (API key) is a second way into a workspace, so a locked workspace is refused there too.
    def test_api_key_request_to_locked_workspace_is_refused(self, gate_on, api_key_client, workspace):
        _lock(workspace)

        response = api_key_client.get(f"/api/v1/workspaces/{workspace.slug}/projects/")

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.data["error_code"] == "workspace_locked"

    def test_api_key_request_in_trial_is_allowed(self, gate_on, api_key_client, workspace):
        response = api_key_client.get(f"/api/v1/workspaces/{workspace.slug}/projects/")

        assert response.status_code == status.HTTP_200_OK


@pytest.mark.contract
@pytest.mark.django_db
class TestPublicDeployBoardLockout:
    def test_anonymous_public_board_of_a_locked_workspace_is_refused(self, gate_on, api_client, workspace):
        _lock(workspace)

        response = api_client.get(f"/api/public/workspaces/{workspace.slug}/project-boards/")

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert response.data["error_code"] == "workspace_locked"


@pytest.mark.contract
@pytest.mark.django_db
class TestLockedWorkspaceStillReadable:
    def test_locked_member_can_read_their_own_membership(self, gate_on, session_client, workspace):
        # The web app reads this first; without it a locked workspace shows "Not Authorized".
        _lock(workspace)

        response = session_client.get(f"/api/workspaces/{workspace.slug}/workspace-members/me/")

        assert response.status_code == status.HTTP_200_OK


@pytest.mark.unit
@pytest.mark.django_db
class TestAnchoredBoardsAreGated:
    class _View:
        workspace_access_exempt = False

    def test_anchored_board_of_a_locked_workspace_is_refused(self, settings, workspace):
        from uuid import uuid4

        from plane.db.models import DeployBoard

        settings.WORKSPACE_ACCESS_GATE_ENABLED = True
        _lock(workspace)
        board = DeployBoard.objects.create(workspace=workspace, entity_name="project", entity_identifier=uuid4())

        assert workspace_access_refusal(self._View(), None, {"anchor": board.anchor}) is not None

    def test_unknown_anchor_is_not_refused(self, settings):
        settings.WORKSPACE_ACCESS_GATE_ENABLED = True

        assert workspace_access_refusal(self._View(), None, {"anchor": "no-such-anchor"}) is None
