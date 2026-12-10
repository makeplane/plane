# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The bulk date update endpoint caps the batch size and handles a repeated work item once."""

from unittest import mock
from uuid import uuid4

import pytest
from rest_framework import status

from plane.app.views.issue.base import MAX_BULK_DATE_UPDATES
from plane.db.models import Issue, Project, ProjectMember


@pytest.fixture
def issue(db, workspace, create_user):
    project = Project.objects.create(name="P", identifier="BDU", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20, is_active=True)
    issue = Issue(name="I", workspace=workspace, project=project)
    issue.save(created_by_id=create_user.id)
    return issue


def _post(session_client, workspace, issue, updates):
    with mock.patch("plane.app.views.issue.base.issue_activity") as issue_activity:
        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/projects/{issue.project_id}/issue-dates/",
            {"updates": updates},
            format="json",
        )
    return response, issue_activity


@pytest.mark.contract
@pytest.mark.django_db
class TestBulkDateUpdateLimit:
    def test_oversized_batch_is_rejected_without_queueing_work(self, session_client, workspace, issue):
        updates = [{"id": str(uuid4()), "start_date": "2024-01-01"} for _ in range(MAX_BULK_DATE_UPDATES + 1)]

        response, issue_activity = _post(session_client, workspace, issue, updates)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        issue_activity.delay.assert_not_called()

    def test_repeated_work_item_is_processed_once(self, session_client, workspace, issue):
        updates = [{"id": str(issue.id), "start_date": "2024-01-01", "target_date": "2024-01-02"}] * 50

        response, issue_activity = _post(session_client, workspace, issue, updates)

        assert response.status_code == status.HTTP_200_OK, response.data
        assert issue_activity.delay.call_count == 2
        issue.refresh_from_db()
        assert str(issue.start_date) == "2024-01-01"
