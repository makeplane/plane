# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Removed (inactive) project members cannot list the project's labels."""

import pytest
from rest_framework import status

from plane.db.models import Label, Project, ProjectMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.mark.contract
@pytest.mark.django_db
class TestLabelActiveMember:
    def test_inactive_member_cannot_list_labels(self, session_client, workspace, create_user):
        project = Project.objects.create(name="P", identifier="LB", workspace=workspace)
        ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20, is_active=False)
        Label.objects.create(name="secret", project=project, workspace=workspace)
        r = session_client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/issue-labels/")
        assert r.status_code == status.HTTP_200_OK
        assert list(r.data) == []

    def test_active_member_can_list_labels(self, session_client, workspace, create_user):
        project = Project.objects.create(name="P", identifier="LB", workspace=workspace)
        ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
        Label.objects.create(name="shown", project=project, workspace=workspace)
        r = session_client.get(f"/api/workspaces/{workspace.slug}/projects/{project.id}/issue-labels/")
        assert [lbl["name"] for lbl in r.data] == ["shown"]
