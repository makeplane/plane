# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Finished logged seconds per work item of a project, read by the Analytic spend chart."""

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.billing.services.entitlements import TIME_TRACKING_FLAG_CODE
from plane.db.models import Issue, IssueWorklog, Project, ProjectMember


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Insights", identifier="INS", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


def _log(issue, user, seconds, running=False):
    IssueWorklog.objects.create(
        issue=issue,
        project=issue.project,
        workspace=issue.workspace,
        user=user,
        duration_seconds=seconds,
        is_running=running,
        is_paused=False,
    )


def _url(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/time-logs/logged-seconds/"


@pytest.mark.django_db
def test_finished_seconds_are_summed_per_work_item(session_client, create_user, project):
    logged = Issue.objects.create(name="logged", project=project)
    empty = Issue.objects.create(name="empty", project=project)
    _log(logged, create_user, 5400)
    _log(logged, create_user, 1800, running=True)
    _log(empty, create_user, 0)

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {str(logged.id): 5400}


@pytest.mark.django_db
def test_refused_while_time_tracking_is_switched_off(session_client, project):
    # An active flag with no plan grant refuses the page's spend data.
    FeatureFlag.objects.create(code=TIME_TRACKING_FLAG_CODE, name="Time tracking", is_active=True)

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_403_FORBIDDEN
