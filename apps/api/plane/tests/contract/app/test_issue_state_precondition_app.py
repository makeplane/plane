# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from datetime import timedelta
from unittest import mock

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import Issue, Project, ProjectMember, State


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("later_change", [None, "state", "sort_order", "revision"])
def test_status_undo_requires_expected_state_and_position(
    workspace, create_user, later_change, django_capture_on_commit_callbacks
):
    project = Project.objects.create(name="Undo", identifier="UNDO", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    before = State.objects.create(name="Before", project=project, workspace=workspace, group="unstarted")
    after = State.objects.create(name="After", project=project, workspace=workspace, group="started")
    issue = Issue.objects.create(name="Moved", project=project, workspace=workspace, state=after, sort_order=20000)
    if later_change == "state":
        Issue.objects.filter(pk=issue.pk).update(state=before)
    if later_change == "sort_order":
        Issue.objects.filter(pk=issue.pk).update(sort_order=30000)

    if later_change == "revision":
        Issue.objects.filter(pk=issue.pk).update(updated_at=issue.updated_at + timedelta(seconds=1))

    client = APIClient()
    client.force_authenticate(user=create_user)
    with (
        mock.patch("plane.app.views.issue.base.issue_activity") as issue_activity,
        mock.patch("plane.app.views.issue.base.model_activity"),
        mock.patch("plane.app.views.issue.base.issue_description_version_task"),
        django_capture_on_commit_callbacks(execute=True),
    ):
        response = client.patch(
            f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/",
            {
                "state_id": str(before.id),
                "sort_order": 10000,
                "expected_state": {
                    "state_id": str(after.id),
                    "sort_order": 20000,
                    "updated_at": issue.updated_at.isoformat(),
                },
            },
            format="json",
        )

    issue.refresh_from_db()
    if later_change:
        assert response.status_code == status.HTTP_409_CONFLICT, response.data
        issue_activity.delay.assert_not_called()
        assert issue.state_id == (before.id if later_change == "state" else after.id)
        assert issue.sort_order == (30000 if later_change == "sort_order" else 20000)
    else:
        assert response.status_code == status.HTTP_204_NO_CONTENT, response.data
        issue_activity.delay.assert_called_once()
        assert "expected_state" not in issue_activity.delay.call_args.kwargs["requested_data"]
        assert issue.state_id == before.id
        assert issue.sort_order == 10000


@pytest.mark.contract
@pytest.mark.django_db
def test_tracking_returns_the_actual_state_before_and_after_the_update(workspace, create_user):
    project = Project.objects.create(name="Undo", identifier="UNDO", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    before = State.objects.create(name="Before", project=project, workspace=workspace, group="unstarted")
    after = State.objects.create(name="After", project=project, workspace=workspace, group="started")
    issue = Issue.objects.create(name="Moved", project=project, workspace=workspace, state=before, sort_order=10000)

    client = APIClient()
    client.force_authenticate(user=create_user)
    response = client.patch(
        f"/api/workspaces/{workspace.slug}/projects/{project.id}/issues/{issue.id}/",
        {"state_id": str(after.id), "sort_order": 20000, "track_state_change": True},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK, response.data
    result = response.json()
    assert result["previous"]["state_id"] == str(before.id)
    assert result["previous"]["sort_order"] == 10000
    assert result["current"]["state_id"] == str(after.id)
    assert result["current"]["sort_order"] == 20000
    assert result["current"]["updated_at"] > result["previous"]["updated_at"]
