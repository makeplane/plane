# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Duplicating a page links the copy only to the project it was duplicated in.

The copy used to be linked to every project the source page is in, so a member of one of those
projects ended up owning an editable page in projects they do not belong to.
"""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Page, Project, ProjectMember, ProjectPage, User, WorkspaceMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


def make_project(workspace, owner, name, identifier):
    project = Project.objects.create(name=name, identifier=identifier, workspace=workspace)
    ProjectMember.objects.create(project=project, member=owner, workspace=workspace, role=20)
    return project


@pytest.fixture
def project_a(db, workspace, create_user):
    return make_project(workspace, create_user, "Alpha", "ALPHA")


@pytest.fixture
def project_b(db, workspace, create_user):
    return make_project(workspace, create_user, "Beta", "BETA")


def member_client(workspace, *projects):
    unique = uuid4().hex[:8]
    user = User.objects.create(email=f"m-{unique}@plane.so", username=f"m_{unique}")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    for project in projects:
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=15)
    client = APIClient()
    client.force_authenticate(user=user)
    return client, user


def make_page(workspace, owner, *projects, access=Page.PUBLIC_ACCESS):
    page = Page.objects.create(workspace=workspace, owned_by=owner, access=access, name="Spec")
    for project in projects:
        ProjectPage.objects.create(workspace=workspace, project=project, page=page)
    return page


def duplicate_url(workspace, project, page):
    return f"/api/workspaces/{workspace.slug}/projects/{project.id}/pages/{page.id}/duplicate/"


def linked_project_ids(page_id):
    return set(ProjectPage.objects.filter(page_id=page_id).values_list("project_id", flat=True))


@pytest.mark.contract
class TestPageDuplicateProjectScope:
    def test_member_of_one_project_gets_a_copy_in_that_project_only(
        self, session_client, workspace, project_a, project_b, create_user
    ):
        page = make_page(workspace, create_user, project_a, project_b)
        client, user = member_client(workspace, project_a)

        response = client.post(duplicate_url(workspace, project_a, page))

        assert response.status_code == status.HTTP_201_CREATED
        copy_id = response.json()["id"]
        assert linked_project_ids(copy_id) == {project_a.id}
        assert response.json()["project_ids"] == [str(project_a.id)]
        assert Page.objects.get(pk=copy_id).owned_by_id == user.id

        # an admin of B sees the source page in B's list but not the copy
        b_pages = session_client.get(f"/api/workspaces/{workspace.slug}/projects/{project_b.id}/pages/")
        assert b_pages.status_code == status.HTTP_200_OK
        b_page_ids = {str(p["id"]) for p in b_pages.json()}
        assert str(page.id) in b_page_ids
        assert copy_id not in b_page_ids

    def test_member_of_both_projects_still_gets_a_copy_in_the_url_project_only(
        self, workspace, project_a, project_b, create_user
    ):
        page = make_page(workspace, create_user, project_a, project_b)
        client, _ = member_client(workspace, project_a, project_b)

        response = client.post(duplicate_url(workspace, project_a, page))

        assert response.status_code == status.HTTP_201_CREATED
        assert linked_project_ids(response.json()["id"]) == {project_a.id}
        assert response.json()["project_ids"] == [str(project_a.id)]

    def test_page_in_one_project_duplicates_as_before(self, workspace, project_a, create_user):
        page = make_page(workspace, create_user, project_a)
        client, user = member_client(workspace, project_a)

        response = client.post(duplicate_url(workspace, project_a, page))

        assert response.status_code == status.HTTP_201_CREATED
        copy = Page.objects.get(pk=response.json()["id"])
        assert copy.name == "Spec (Copy)"
        assert copy.owned_by_id == user.id
        assert linked_project_ids(copy.id) == {project_a.id}
        assert response.json()["project_ids"] == [str(project_a.id)]
        assert linked_project_ids(page.id) == {project_a.id}

    def test_private_page_of_someone_else_cannot_be_duplicated(self, workspace, project_a, create_user):
        page = make_page(workspace, create_user, project_a, access=Page.PRIVATE_ACCESS)
        client, _ = member_client(workspace, project_a)
        page_count = Page.objects.count()

        response = client.post(duplicate_url(workspace, project_a, page))

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert Page.objects.count() == page_count

    def test_asset_copy_task_gets_the_url_project(self, workspace, project_a, project_b, create_user):
        page = make_page(workspace, create_user, project_a, project_b)
        client, _ = member_client(workspace, project_a, project_b)

        for project in (project_a, project_b):
            with mock.patch("plane.app.views.page.base.copy_s3_objects_of_description_and_assets") as copy_task:
                response = client.post(duplicate_url(workspace, project, page))

            assert response.status_code == status.HTTP_201_CREATED
            copy_task.delay.assert_called_once()
            kwargs = copy_task.delay.call_args.kwargs
            assert str(kwargs["project_id"]) == str(project.id)
            assert str(kwargs["entity_identifier"]) == response.json()["id"]
