# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Admins listing and revoking other users' personal API tokens."""

from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from plane.db.models import (
    APIToken,
    APITokenRevocation,
    APITokenWorkspaceAccess,
    Profile,
    User,
    Workspace,
    WorkspaceMember,
)
from plane.license.models import Instance, InstanceAdmin

pytestmark = [pytest.mark.contract, pytest.mark.django_db]


@pytest.fixture(autouse=True)
def no_celery():
    with patch("celery.app.task.Task.delay"):
        yield


def make_user(name):
    return User.objects.create(email=f"{name}@example.com", username=f"{name}-{uuid4().hex[:6]}", display_name=name)


def client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def call_api(token, workspace):
    """Use the token against the public API of a workspace."""
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=token.token)
    return client.get(f"/api/v1/workspaces/{workspace.slug}/projects/")


@pytest.fixture
def other_workspace(create_user):
    workspace = Workspace.objects.create(name="Other", slug="other", owner=create_user)
    WorkspaceMember.objects.create(workspace=workspace, member=create_user, role=20)
    return workspace


@pytest.fixture
def ravi(workspace, other_workspace):
    """A member of both workspaces."""
    user = make_user("ravi")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    WorkspaceMember.objects.create(workspace=other_workspace, member=user, role=15)
    return user


@pytest.fixture
def token(ravi):
    return APIToken.objects.create(user=ravi, label="weekly-report")


@pytest.fixture
def instance_admin(db):
    user = make_user("root")
    instance = Instance.objects.create(
        instance_name="Test", instance_id=uuid4().hex, current_version="1.0.0", last_checked_at=timezone.now()
    )
    InstanceAdmin.objects.create(instance=instance, user=user, role=20)
    return user


class TestWorkspaceTokenList:
    def test_lists_tokens_used_in_the_workspace_without_the_secret(self, workspace, create_user, ravi, token):
        assert call_api(token, workspace).status_code == 200

        response = client_for(create_user).get(f"/api/workspaces/{workspace.slug}/api-tokens/")

        assert response.status_code == 200
        (row,) = response.data["results"]
        assert str(row["id"]) == str(token.id)
        assert row["label"] == "weekly-report"
        assert row["owner"]["email"] == ravi.email
        assert row["last_used"] is not None
        assert row["is_revoked"] is False
        assert token.token not in response.content.decode()

    def test_does_not_reveal_tokens_used_only_in_another_workspace(
        self, workspace, other_workspace, create_user, token
    ):
        call_api(token, other_workspace)
        response = client_for(create_user).get(f"/api/workspaces/{workspace.slug}/api-tokens/")
        assert response.data["results"] == []

    def test_use_by_a_non_member_is_not_recorded(self, workspace):
        outsider_token = APIToken.objects.create(user=make_user("outsider"), label="outsider")
        call_api(outsider_token, workspace)
        assert not APITokenWorkspaceAccess.objects.exists()

    def test_search(self, workspace, create_user, token):
        call_api(token, workspace)
        url = f"/api/workspaces/{workspace.slug}/api-tokens/"
        assert len(client_for(create_user).get(url, {"search": "RAVI"}).data["results"]) == 1
        assert client_for(create_user).get(url, {"search": "nobody"}).data["results"] == []

    def test_deleted_tokens_are_not_listed(self, workspace, create_user, token):
        call_api(token, workspace)
        token.delete()
        response = client_for(create_user).get(f"/api/workspaces/{workspace.slug}/api-tokens/")
        assert response.data["results"] == []

    def test_last_used_is_refreshed(self, workspace, token):
        call_api(token, workspace)
        old = timezone.now() - timedelta(days=3)
        APITokenWorkspaceAccess.objects.update(last_used=old)
        call_api(token, workspace)
        assert APITokenWorkspaceAccess.objects.get().last_used > old


class TestWorkspaceTokenRevoke:
    def test_revokes_only_in_that_workspace(self, workspace, other_workspace, create_user, ravi, token):
        call_api(token, workspace)
        url = f"/api/workspaces/{workspace.slug}/api-tokens/{token.id}/revoke/"
        assert client_for(create_user).post(url).status_code == 204

        assert call_api(token, workspace).status_code == 403
        assert call_api(token, other_workspace).status_code == 200
        token.refresh_from_db()
        assert token.is_active is True

        record = APITokenRevocation.objects.get()
        assert (record.token_label, record.owner, record.workspace) == ("weekly-report", ravi, workspace)
        assert (record.revoked_by, record.reason) == (create_user, "admin")

    def test_revoking_twice_records_it_once(self, workspace, create_user, token):
        call_api(token, workspace)
        url = f"/api/workspaces/{workspace.slug}/api-tokens/{token.id}/revoke/"
        client_for(create_user).post(url)
        assert client_for(create_user).post(url).status_code == 204
        assert APITokenRevocation.objects.count() == 1

    def test_cannot_revoke_a_token_from_another_workspace(self, workspace, other_workspace, create_user, token):
        call_api(token, other_workspace)
        url = f"/api/workspaces/{workspace.slug}/api-tokens/{token.id}/revoke/"
        assert client_for(create_user).post(url).status_code == 404
        assert call_api(token, other_workspace).status_code == 200

    @pytest.mark.parametrize("role", [5, 15])
    def test_only_workspace_admins_have_access(self, workspace, token, role):
        call_api(token, workspace)
        user = make_user("limited")
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
        client = client_for(user)
        base = f"/api/workspaces/{workspace.slug}/api-tokens/"
        assert client.get(base).status_code == 403
        assert client.get(f"{base}revocations/").status_code == 403
        assert client.post(f"{base}{token.id}/revoke/").status_code == 403
        assert call_api(token, workspace).status_code == 200

    def test_history_is_limited_to_the_workspace(self, workspace, other_workspace, create_user, token):
        call_api(token, workspace)
        client = client_for(create_user)
        client.post(f"/api/workspaces/{workspace.slug}/api-tokens/{token.id}/revoke/")

        (row,) = client.get(f"/api/workspaces/{workspace.slug}/api-tokens/revocations/").data["results"]
        assert row["token_label"] == "weekly-report"
        assert row["revoked_by"]["email"] == create_user.email
        other = client.get(f"/api/workspaces/{other_workspace.slug}/api-tokens/revocations/")
        assert other.data["results"] == []


class TestInstanceTokens:
    def test_list_and_revoke_everywhere(self, workspace, other_workspace, instance_admin, token):
        call_api(token, workspace)
        client = client_for(instance_admin)

        response = client.get("/api/instances/api-tokens/")
        assert response.status_code == 200
        assert [row["label"] for row in response.data["results"]] == ["weekly-report"]
        assert token.token not in response.content.decode()

        assert client.post(f"/api/instances/api-tokens/{token.id}/revoke/").status_code == 204
        assert call_api(token, workspace).status_code in (401, 403)
        assert call_api(token, other_workspace).status_code in (401, 403)

        (row,) = client.get("/api/instances/api-tokens/revocations/").data["results"]
        assert row["workspace"] is None
        assert row["reason"] == "admin"

    def test_workspace_admin_is_not_enough(self, instance_admin, create_user, workspace, token):
        client = client_for(create_user)
        assert client.get("/api/instances/api-tokens/").status_code == 403
        assert client.get("/api/instances/api-tokens/revocations/").status_code == 403
        assert client.post(f"/api/instances/api-tokens/{token.id}/revoke/").status_code == 403

    def test_unknown_token(self, instance_admin):
        response = client_for(instance_admin).post(f"/api/instances/api-tokens/{uuid4()}/revoke/")
        assert response.status_code == 404


class TestMembershipCleanup:
    def test_removed_member_stays_blocked_after_rejoining(self, workspace, other_workspace, create_user, ravi, token):
        call_api(token, workspace)
        call_api(token, other_workspace)
        member = WorkspaceMember.objects.get(workspace=workspace, member=ravi)

        response = client_for(create_user).delete(f"/api/workspaces/{workspace.slug}/members/{member.id}/")
        assert response.status_code == 204

        WorkspaceMember.objects.filter(pk=member.pk).update(is_active=True)
        assert call_api(token, workspace).status_code == 403
        assert call_api(token, other_workspace).status_code == 200
        record = APITokenRevocation.objects.get()
        assert (record.reason, record.revoked_by) == ("member_removed", create_user)

    def test_token_never_used_in_the_workspace_is_blocked_too(self, workspace, create_user, ravi, token):
        member = WorkspaceMember.objects.get(workspace=workspace, member=ravi)
        client_for(create_user).delete(f"/api/workspaces/{workspace.slug}/members/{member.id}/")

        WorkspaceMember.objects.filter(pk=member.pk).update(is_active=True)
        assert call_api(token, workspace).status_code == 403
        # Never used there, so it stays out of the admin list and history
        assert client_for(create_user).get(f"/api/workspaces/{workspace.slug}/api-tokens/").data["results"] == []
        assert not APITokenRevocation.objects.exists()

    def test_leaving_blocks_tokens(self, workspace, ravi, token):
        call_api(token, workspace)
        assert client_for(ravi).post(f"/api/workspaces/{workspace.slug}/members/leave/").status_code == 204
        assert APITokenWorkspaceAccess.objects.get().is_active is False
        assert APITokenRevocation.objects.get().reason == "member_left"

    def test_deactivating_the_account_revokes_every_token(self, ravi, token):
        Profile.objects.get_or_create(user=ravi)
        assert client_for(ravi).delete("/api/users/me/").status_code == 204
        token.refresh_from_db()
        assert token.is_active is False
        assert APITokenRevocation.objects.get().reason == "account_deactivated"
