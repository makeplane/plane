# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Issue lookup by identifier answers 404 for projects the caller is not in, same as for missing ones."""

import pytest
from rest_framework import status

from plane.db.models import Issue, Project, ProjectMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.mark.contract
@pytest.mark.django_db
class TestIssueIdentifierEnumeration:
    def test_non_member_project_matches_missing_project(self, session_client, workspace):
        Project.objects.create(name="P", identifier="SEC", workspace=workspace)
        base = f"/api/workspaces/{workspace.slug}/work-items/"
        existing = session_client.get(base + "SEC-1/")
        missing = session_client.get(base + "NOPE-1/")
        assert existing.status_code == missing.status_code == status.HTTP_404_NOT_FOUND

    def test_member_still_resolves_issue(self, session_client, workspace, create_user):
        project = Project.objects.create(name="P", identifier="SEC", workspace=workspace)
        ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
        issue = Issue.objects.create(name="i", project=project, workspace=workspace)
        r = session_client.get(f"/api/workspaces/{workspace.slug}/work-items/SEC-{issue.sequence_id}/")
        assert r.status_code == status.HTTP_200_OK
