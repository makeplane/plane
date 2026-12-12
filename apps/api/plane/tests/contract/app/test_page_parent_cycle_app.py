# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A page can't be nested under itself or its own sub-pages, and archiving survives a loop anyway.

``partial_update`` only checked that the new parent was in the same project, so a page could be its
own parent. Archive then ran a ``WITH RECURSIVE ... UNION ALL`` over the children with no cycle
guard, which never ended (default deployments set no statement timeout).
"""

import pytest
from django.db import connection
from rest_framework import status

from plane.db.models import Page, Project, ProjectMember, ProjectPage


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Pages", identifier="PG", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def make_page(workspace, project, create_user):
    def make(name, parent=None):
        page = Page.objects.create(
            workspace=workspace, owned_by=create_user, access=Page.PUBLIC_ACCESS, name=name, parent=parent
        )
        ProjectPage.objects.create(workspace=workspace, project=project, page=page)
        return page

    return make


def page_url(project, page, suffix=""):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/pages/{page.id}/{suffix}"


@pytest.mark.contract
@pytest.mark.django_db
class TestPageParentCycle:
    def test_page_cannot_be_its_own_parent(self, session_client, project, make_page):
        page = make_page("Root")

        response = session_client.patch(page_url(project, page), {"parent": str(page.id)}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        page.refresh_from_db()
        assert page.parent_id is None

    def test_page_cannot_move_under_its_descendant(self, session_client, project, make_page):
        root = make_page("Root")
        child = make_page("Child", parent=root)
        grandchild = make_page("Grandchild", parent=child)

        response = session_client.patch(page_url(project, root), {"parent": str(grandchild.id)}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        root.refresh_from_db()
        assert root.parent_id is None

    def test_page_can_move_under_another_branch(self, session_client, project, make_page):
        root = make_page("Root")
        child = make_page("Child", parent=root)
        other = make_page("Other")

        response = session_client.patch(page_url(project, child), {"parent": str(other.id)}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        child.refresh_from_db()
        assert child.parent_id == other.id

    def test_archive_ends_on_an_existing_loop(self, session_client, project, make_page):
        first = make_page("First")
        second = make_page("Second", parent=first)
        # A loop stored before the fix: first -> second -> first
        Page.objects.filter(id=first.id).update(parent=second)
        with connection.cursor() as cursor:
            cursor.execute("SET statement_timeout = '3s'")

        response = session_client.post(page_url(project, first, "archive/"), format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        assert Page.objects.filter(id__in=[first.id, second.id], archived_at__isnull=False).count() == 2
