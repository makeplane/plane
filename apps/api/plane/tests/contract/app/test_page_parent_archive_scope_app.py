# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
A member cannot pull another user's page under their own page and archive it:
only the owner or a project admin may change a page's parent.
"""

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Page, Project, ProjectMember, ProjectPage, User, WorkspaceMember


def _page_url(slug, project_id, page_id, suffix=""):
    return f"/api/workspaces/{slug}/projects/{project_id}/pages/{page_id}/{suffix}"


def _user(workspace, project, role):
    unique_id = uuid4().hex[:8]
    user = User.objects.create(email=f"u-{unique_id}@plane.so", username=f"u_{unique_id}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
    return user


def _page(workspace, project, owner, access=Page.PUBLIC_ACCESS):
    page = Page.objects.create(workspace=workspace, owned_by=owner, access=access, name="Page")
    ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return page


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Pages Project", identifier="PP", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.mark.contract
@pytest.mark.django_db
class TestPageParentArchiveScope:
    def test_member_cannot_reparent_foreign_page_to_archive_it(self, workspace, project):
        attacker = _user(workspace, project, 15)
        victim = _user(workspace, project, 15)
        third = _user(workspace, project, 15)
        own = _page(workspace, project, attacker)
        target = _page(workspace, project, victim)
        child = _page(workspace, project, third, access=Page.PRIVATE_ACCESS)
        Page.objects.filter(pk=child.pk).update(parent=target)

        client = APIClient()
        client.force_authenticate(user=attacker)
        response = client.patch(
            _page_url(workspace.slug, project.id, target.id), {"parent": str(own.id)}, format="json"
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST

        client.post(_page_url(workspace.slug, project.id, own.id, "archive/"))
        target.refresh_from_db()
        child.refresh_from_db()
        assert target.parent_id is None
        assert target.archived_at is None
        assert child.archived_at is None

    def test_owner_can_still_set_parent(self, workspace, project):
        owner = _user(workspace, project, 15)
        parent = _page(workspace, project, owner)
        page = _page(workspace, project, owner)

        client = APIClient()
        client.force_authenticate(user=owner)
        response = client.patch(
            _page_url(workspace.slug, project.id, page.id), {"parent": str(parent.id)}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK, response.data
        page.refresh_from_db()
        assert page.parent_id == parent.id

    def test_member_can_still_edit_foreign_public_page(self, workspace, project):
        member = _user(workspace, project, 15)
        page = _page(workspace, project, _user(workspace, project, 15))

        client = APIClient()
        client.force_authenticate(user=member)
        response = client.patch(_page_url(workspace.slug, project.id, page.id), {"name": "New"}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
