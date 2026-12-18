# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""``can_modify_asset`` follows the project that owns an asset through its issue, comment
or page when the row has no ``project_id`` (legacy uploads), and keeps a draft asset to
its creator. So delete and restore are denied to workspace members outside the project,
to project guests, and to other members on a draft."""

from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import DraftIssue, FileAsset, Issue, Project, ProjectMember, User, WorkspaceMember

ENTITY = FileAsset.EntityTypeContext


def _user(prefix):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"{prefix}-{unique}@plane.so", username=f"{prefix}_{unique}")
    user.set_password("test-password")
    user.save()
    return user


def _client(workspace, user, project_role=None, project=None):
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15, is_active=True)
    if project_role:
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=project_role)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="P", identifier="LEG", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


def _legacy_asset(workspace, project, owner, deleted=True, **extra):
    """An uploaded issue-description image bound to an issue but without project_id."""
    issue = Issue.objects.create(name="i", project=project, workspace=workspace)
    asset = FileAsset(
        attributes={"name": "i.png", "type": "image/png", "size": 1},
        asset=f"{workspace.id}/{uuid4().hex}-i.png",
        size=1,
        workspace=workspace,
        issue=issue,
        entity_type=ENTITY.ISSUE_DESCRIPTION,
        is_uploaded=True,
        is_deleted=deleted,
        deleted_at=timezone.now() if deleted else None,
        **extra,
    )
    asset.save(created_by_id=owner.id)
    return asset


def _key(asset):
    return asset.asset.name.split("/", 1)[1]


def _restore(client, workspace, asset):
    return client.post(f"/api/assets/v2/workspaces/{workspace.slug}/restore/{asset.id}/")


@pytest.mark.contract
@pytest.mark.django_db
class TestLegacyAssetProjectScope:
    def test_restore_denied_to_workspace_member_outside_project(self, workspace, project, create_user):
        asset = _legacy_asset(workspace, project, create_user)
        response = _restore(_client(workspace, _user("out")), workspace, asset)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        asset.refresh_from_db()
        assert asset.is_deleted is True

    def test_v1_restore_denied_to_workspace_member_outside_project(self, workspace, project, create_user):
        # The v1 route looks assets up through the default manager, so the row is not flagged deleted
        asset = _legacy_asset(workspace, project, create_user, deleted=False)
        client = _client(workspace, _user("out"))
        response = client.post(f"/api/workspaces/file-assets/{workspace.id}/{_key(asset)}/restore/")
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_v1_delete_denied_to_workspace_member_outside_project(self, workspace, project, create_user):
        asset = _legacy_asset(workspace, project, create_user, deleted=False)
        client = _client(workspace, _user("out"))
        response = client.delete(f"/api/workspaces/file-assets/{workspace.id}/{_key(asset)}/")
        assert response.status_code == status.HTTP_403_FORBIDDEN
        asset.refresh_from_db()
        assert asset.is_deleted is False

    def test_project_guest_cannot_delete_legacy_asset(self, workspace, project, create_user):
        project.guest_view_all_features = True
        project.save(update_fields=["guest_view_all_features"])
        asset = _legacy_asset(workspace, project, create_user, deleted=False)
        client = _client(workspace, _user("guest"), project_role=5, project=project)
        response = client.delete(f"/api/assets/v2/workspaces/{workspace.slug}/{asset.id}/")
        assert response.status_code == status.HTTP_403_FORBIDDEN
        asset.refresh_from_db()
        assert asset.is_deleted is False

    def test_project_member_can_restore_legacy_asset(self, workspace, project, create_user):
        asset = _legacy_asset(workspace, project, create_user)
        client = _client(workspace, _user("mem"), project_role=15, project=project)
        response = _restore(client, workspace, asset)
        assert response.status_code == status.HTTP_204_NO_CONTENT
        asset.refresh_from_db()
        assert asset.is_deleted is False

    def test_restore_denied_to_member_on_another_users_draft(self, workspace, project, create_user):
        draft = DraftIssue.objects.create(name="d", workspace=workspace, project=project)
        asset = FileAsset(
            attributes={"name": "d.png", "type": "image/png", "size": 1},
            asset=f"{workspace.id}/{uuid4().hex}-d.png",
            size=1,
            workspace=workspace,
            project=project,
            draft_issue=draft,
            entity_type=ENTITY.DRAFT_ISSUE_DESCRIPTION,
            is_uploaded=True,
            is_deleted=True,
            deleted_at=timezone.now(),
        )
        asset.save(created_by_id=create_user.id)
        client = _client(workspace, _user("mem"), project_role=15, project=project)
        response = _restore(client, workspace, asset)
        assert response.status_code == status.HTTP_403_FORBIDDEN
        asset.refresh_from_db()
        assert asset.is_deleted is True
