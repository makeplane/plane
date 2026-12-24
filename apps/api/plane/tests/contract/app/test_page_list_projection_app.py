# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Project Page and version lists should not load the bodies needed by detail views."""

from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework import status

from plane.db.models import Label, Page, PageLabel, PageVersion, Project, ProjectMember, ProjectPage

BODY_FIELDS = ("description_html", "description_json", "description_binary", "description_stripped")


def _assert_metadata_query(queries, model, omitted):
    # Ignore unrelated permission checks. A deferred field read would issue
    # another SELECT against this same table during serialization.
    table = connection.ops.quote_name(model._meta.db_table)
    selects = [query["sql"] for query in queries if f"FROM {table} " in query["sql"]]
    assert len(selects) == 1
    for field in omitted:
        assert f"{table}.{connection.ops.quote_name(field)}" not in selects[0]


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(workspace=workspace, name="Pages", identifier="PGS")
    ProjectMember.objects.create(workspace=workspace, project=project, member=create_user, role=20)
    return project


def _page(project, owner, name):
    page = Page.objects.create(
        workspace=project.workspace, owned_by=owner, name=name, description_html=f"<p>{name}</p>"
    )
    ProjectPage.objects.create(workspace=project.workspace, project=project, page=page)
    return page


@pytest.mark.contract
@pytest.mark.django_db
class TestPageListProjection:
    def test_pages(self, project, create_user, session_client):
        page = _page(project, create_user, "Alpha")
        label = Label.objects.create(name="Docs", project=project)
        PageLabel.objects.create(workspace=project.workspace, page=page, label=label)
        url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/pages/"

        with CaptureQueriesContext(connection) as single:
            assert session_client.get(url, {"order_by": "name"}).status_code == status.HTTP_200_OK
        single_count = len(single)
        _page(project, create_user, "Beta")
        with CaptureQueriesContext(connection) as queries:
            response = session_client.get(url, {"order_by": "name"})
        assert len(queries) == single_count

        assert response.status_code == status.HTTP_200_OK
        assert [row["name"] for row in response.json()] == ["Alpha", "Beta"]
        assert all(row["project_ids"] == [str(project.id)] for row in response.json())
        assert response.json()[0]["label_ids"] == [str(label.id)]
        _assert_metadata_query(queries, Page, BODY_FIELDS)

        detail = session_client.get(f"{url}{page.id}/", {"track_visit": "false"})
        assert detail.status_code == status.HTTP_200_OK
        assert detail.json()["description_html"] == page.description_html

    def test_versions(self, project, create_user, session_client):
        page = _page(project, create_user, "History")
        versions = [
            PageVersion.objects.create(
                workspace=project.workspace,
                page=page,
                owned_by=create_user,
                description_html=f"<p>{text}</p>",
                description_json={"text": text},
            )
            for text in ("Before", "After")
        ]
        PageVersion.objects.filter(pk=versions[0].pk).update(created_at=versions[1].created_at - timedelta(days=1))
        url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/pages/{page.id}/versions/"

        with CaptureQueriesContext(connection) as queries:
            response = session_client.get(url)

        assert response.status_code == status.HTTP_200_OK
        assert [row["id"] for row in response.json()] == [str(version.id) for version in reversed(versions)]
        _assert_metadata_query(queries, PageVersion, (*BODY_FIELDS, "sub_pages_data"))

        version = versions[-1]
        detail = session_client.get(f"{url}{version.id}/")
        assert detail.status_code == status.HTTP_200_OK
        assert detail.json()["description_html"] == version.description_html
        assert detail.json()["description_json"] == version.description_json
