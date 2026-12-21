# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The search-issues anchor (issue_id) is only honoured when the caller may view it."""

from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import Issue, Project, ProjectMember, Workspace

URL = "/api/workspaces/{slug}/projects/{pid}/search-issues/"


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="P", identifier="SP", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.mark.contract
@pytest.mark.django_db
class TestSearchIssueAnchorScope:
    def test_unknown_anchor_is_not_a_500(self, session_client, workspace, project):
        r = session_client.get(
            URL.format(slug=workspace.slug, pid=project.id), {"sub_issue": "true", "issue_id": str(uuid4())}
        )
        assert r.status_code == status.HTTP_200_OK

    def test_foreign_workspace_anchor_is_not_a_500(self, session_client, workspace, project, create_user):
        other_ws = Workspace.objects.create(name="O", owner=create_user, slug="other-ws")
        other = Project.objects.create(name="O", identifier="OT", workspace=other_ws)
        foreign = Issue.objects.create(name="x", project=other, workspace=other_ws)
        r = session_client.get(
            URL.format(slug=workspace.slug, pid=project.id), {"sub_issue": "true", "issue_id": str(foreign.id)}
        )
        assert r.status_code == status.HTTP_200_OK

    def test_hidden_anchor_does_not_leak_parent_link(self, session_client, workspace, project):
        # Anchor lives in a project the caller is not in; its parent is visible to the caller.
        other = Project.objects.create(name="Hid", identifier="HD", workspace=workspace)
        visible_parent = Issue.objects.create(name="parent", project=project, workspace=workspace)
        hidden = Issue.objects.create(name="hidden", project=other, workspace=workspace, parent=visible_parent)
        r = session_client.get(
            URL.format(slug=workspace.slug, pid=project.id), {"parent": "true", "issue_id": str(hidden.id)}
        )
        assert r.status_code == status.HTTP_200_OK
        assert str(visible_parent.id) in {str(i["id"]) for i in r.data}
