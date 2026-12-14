# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Archiving a page finishes even when its parent links form a loop.

Archive ran a ``WITH RECURSIVE ... UNION ALL`` over the page's children with no cycle guard, so a
loop in the tree made it recurse forever (default deployments set no statement timeout).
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


@pytest.mark.contract
@pytest.mark.django_db
def test_archive_ends_on_a_parent_loop(session_client, project, make_page):
    first = make_page("First")
    second = make_page("Second", parent=first)
    # A loop in the stored tree: first -> second -> first
    Page.objects.filter(id=first.id).update(parent=second)
    with connection.cursor() as cursor:
        cursor.execute("SET statement_timeout = '3s'")

    response = session_client.post(
        f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/pages/{first.id}/archive/", format="json"
    )

    assert response.status_code == status.HTTP_200_OK, response.data
    assert Page.objects.filter(id__in=[first.id, second.id], archived_at__isnull=False).count() == 2
