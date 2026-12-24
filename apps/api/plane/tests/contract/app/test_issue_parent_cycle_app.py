# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests: the app API must not create parent loops between work items.

Both ways the web app sets a parent are covered: updating the work item
(``PATCH .../issues/<id>/``) and adding existing work items as sub-work items
(``POST .../issues/<id>/sub-issues/``).
"""

import pytest
from rest_framework import status

from plane.db.models import Issue, Project, ProjectMember, State

ISSUE_URL = "/api/workspaces/{slug}/projects/{project_id}/issues/{issue_id}/"
SUB_ISSUES_URL = "/api/workspaces/{slug}/projects/{project_id}/issues/{issue_id}/sub-issues/"


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Test Project", identifier="TP", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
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


@pytest.fixture
def orphan(db, workspace, project):
    return Issue.objects.create(name="Orphan", project=project, workspace=workspace)


@pytest.mark.contract
class TestIssueParentCycleApp:
    @pytest.mark.django_db
    def test_patch_self_parent_is_rejected(self, session_client, workspace, project, parent, grandparent):
        url = ISSUE_URL.format(slug=workspace.slug, project_id=project.id, issue_id=parent.id)

        response = session_client.patch(url, {"parent_id": str(parent.id)}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        parent.refresh_from_db()
        assert parent.parent_id == grandparent.id

    @pytest.mark.django_db
    def test_patch_parent_to_descendant_is_rejected(self, session_client, workspace, project, grandparent, child):
        url = ISSUE_URL.format(slug=workspace.slug, project_id=project.id, issue_id=grandparent.id)

        response = session_client.patch(url, {"parent_id": str(child.id)}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        grandparent.refresh_from_db()
        assert grandparent.parent_id is None

    @pytest.mark.django_db
    def test_add_self_as_sub_issue_is_rejected(self, session_client, workspace, project, parent, grandparent):
        url = SUB_ISSUES_URL.format(slug=workspace.slug, project_id=project.id, issue_id=parent.id)

        response = session_client.post(url, {"sub_issue_ids": [str(parent.id)]}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        parent.refresh_from_db()
        assert parent.parent_id == grandparent.id

    @pytest.mark.django_db
    def test_add_ancestor_as_sub_issue_is_rejected(self, session_client, workspace, project, grandparent, child):
        url = SUB_ISSUES_URL.format(slug=workspace.slug, project_id=project.id, issue_id=child.id)

        response = session_client.post(url, {"sub_issue_ids": [str(grandparent.id)]}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        grandparent.refresh_from_db()
        assert grandparent.parent_id is None

    @pytest.mark.django_db
    def test_add_unrelated_sub_issue_still_works(self, session_client, workspace, project, parent, orphan, mock_celery):
        url = SUB_ISSUES_URL.format(slug=workspace.slug, project_id=project.id, issue_id=parent.id)

        response = session_client.post(url, {"sub_issue_ids": [str(orphan.id)]}, format="json")

        assert response.status_code == status.HTTP_200_OK
        orphan.refresh_from_db()
        assert orphan.parent_id == parent.id
