# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A label's parent must be a label of the same project, on every app label write."""

from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import Label, Project, ProjectMember
from plane.tests.factories import WorkspaceFactory


def _project(workspace, user):
    project = Project.objects.create(name=uuid4().hex, identifier=uuid4().hex[:5].upper(), workspace=workspace)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=20)
    return project


@pytest.fixture
def project(workspace, create_user):
    return _project(workspace, create_user)


@pytest.fixture
def label(project):
    return Label.objects.create(name="Bug", project=project)


@pytest.fixture(params=["same workspace", "another workspace"])
def other_project_label(request, workspace, create_user):
    if request.param == "another workspace":
        workspace = WorkspaceFactory(owner=create_user)
    return Label.objects.create(name="Elsewhere", project=_project(workspace, create_user))


def _url(project, label=None):
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issue-labels/"
    return f"{url}{label.id}/" if label else url


@pytest.mark.contract
@pytest.mark.django_db
class TestLabelParentProjectScope:
    def test_create_rejects_parent_from_another_project(self, session_client, project, other_project_label):
        response = session_client.post(
            _url(project), {"name": "Child", "parent": str(other_project_label.id)}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert set(response.data) == {"parent"}
        assert not Label.objects.filter(project=project).exists()

    @pytest.mark.parametrize("method", ["patch", "put"])
    def test_update_rejects_parent_from_another_project(
        self, session_client, project, label, other_project_label, method
    ):
        response = getattr(session_client, method)(
            _url(project, label), {"name": "Renamed", "parent": str(other_project_label.id)}, format="json"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert set(response.data) == {"parent"}
        label.refresh_from_db()
        assert (label.name, label.parent_id) == ("Bug", None)

    def test_create_accepts_parent_from_the_same_project(self, session_client, project, label):
        response = session_client.post(_url(project), {"name": "Child", "parent": str(label.id)}, format="json")

        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert Label.objects.get(project=project, name="Child").parent_id == label.id

    @pytest.mark.parametrize("method", ["patch", "put"])
    def test_update_sets_and_clears_parent_in_the_same_project(self, session_client, project, label, method):
        parent = Label.objects.create(name="Group", project=project)
        update = getattr(session_client, method)

        response = update(_url(project, label), {"name": "Bug", "parent": str(parent.id)}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        label.refresh_from_db()
        assert label.parent_id == parent.id

        response = update(_url(project, label), {"name": "Bug", "parent": None}, format="json")
        assert response.status_code == status.HTTP_200_OK, response.data
        label.refresh_from_db()
        assert label.parent_id is None
