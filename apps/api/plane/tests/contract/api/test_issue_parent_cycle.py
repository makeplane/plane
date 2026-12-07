# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from rest_framework import status

from plane.celery import app as celery_app
from plane.db.models import Issue, Project, ProjectMember, State


@pytest.fixture(autouse=True)
def celery_eager():
    original_always_eager = celery_app.conf.task_always_eager
    original_eager_propagates = celery_app.conf.task_eager_propagates
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = False
    yield
    celery_app.conf.task_always_eager = original_always_eager
    celery_app.conf.task_eager_propagates = original_eager_propagates


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Test Project", identifier="TP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(
        name="Backlog",
        color="#000000",
        group="backlog",
        default=True,
        project=project,
        workspace=workspace,
        created_by=create_user,
    )
    return project


@pytest.fixture
def grandparent(db, workspace, project):
    return Issue.objects.create(name="Grandparent", project=project, workspace=workspace)


@pytest.fixture
def parent(db, workspace, project, grandparent):
    return Issue.objects.create(name="Parent", project=project, workspace=workspace, parent=grandparent)


@pytest.fixture
def child(db, workspace, project, parent):
    return Issue.objects.create(name="Child", project=project, workspace=workspace, parent=parent)


@pytest.mark.contract
class TestIssueParentCycleContract:
    """
    Contract: the external REST API must not let a work item become its own
    parent, or a sub-work item of one of its own descendants.
    """

    def get_detail_url(self, workspace_slug, project_id, issue_id):
        return f"/api/v1/workspaces/{workspace_slug}/projects/{project_id}/issues/{issue_id}/"

    @pytest.mark.django_db
    def test_self_parent_is_rejected(self, api_key_client, workspace, project, parent, grandparent):
        url = self.get_detail_url(workspace.slug, project.id, parent.id)

        response = api_key_client.patch(url, {"parent": str(parent.id)}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        parent.refresh_from_db()
        assert parent.parent_id == grandparent.id

    @pytest.mark.django_db
    def test_parent_set_to_direct_child_is_rejected(self, api_key_client, workspace, project, parent, child):
        url = self.get_detail_url(workspace.slug, project.id, parent.id)

        response = api_key_client.patch(url, {"parent": str(child.id)}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.django_db
    def test_parent_set_to_grandchild_is_rejected(self, api_key_client, workspace, project, grandparent, child):
        url = self.get_detail_url(workspace.slug, project.id, grandparent.id)

        response = api_key_client.patch(url, {"parent": str(child.id)}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        grandparent.refresh_from_db()
        assert grandparent.parent_id is None

    @pytest.mark.django_db
    def test_valid_reparent_still_works(self, api_key_client, workspace, project, grandparent, child):
        url = self.get_detail_url(workspace.slug, project.id, child.id)

        response = api_key_client.patch(url, {"parent": str(grandparent.id)}, format="json")

        assert response.status_code == status.HTTP_200_OK
        child.refresh_from_db()
        assert child.parent_id == grandparent.id
