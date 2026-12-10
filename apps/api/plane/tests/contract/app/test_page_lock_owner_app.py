# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Only the page owner or a project admin can lock a page.

Any project member could lock any public page, which rejects every edit until an owner or admin
unlocks it (unlock is limited to them).
"""

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Page, Project, ProjectMember, ProjectPage, User, WorkspaceMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Pages", identifier="PG", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


def member_client(workspace, project):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"m-{unique}@plane.so", username=f"m_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=15)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, user


def make_page(workspace, project, owner):
    page = Page.objects.create(workspace=workspace, owned_by=owner, access=Page.PUBLIC_ACCESS, name="P")
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return page


def lock_url(workspace, project, page):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/lock/"


@pytest.mark.contract
class TestPageLockOwner:
    def test_member_cannot_lock_someone_elses_page(self, workspace, project, create_user):
        page = make_page(workspace, project, create_user)
        client, _ = member_client(workspace, project)

        response = client.post(lock_url(workspace, project, page))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        page.refresh_from_db()
        assert page.is_locked is False

    def test_owner_can_lock(self, workspace, project):
        client, user = member_client(workspace, project)
        page = make_page(workspace, project, user)

        assert client.post(lock_url(workspace, project, page)).status_code == status.HTTP_204_NO_CONTENT
        page.refresh_from_db()
        assert page.is_locked is True

    def test_admin_can_lock_someone_elses_page(self, session_client, workspace, project, create_user):
        client, user = member_client(workspace, project)
        page = make_page(workspace, project, user)

        assert session_client.post(lock_url(workspace, project, page)).status_code == status.HTTP_204_NO_CONTENT
