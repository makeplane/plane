# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""``WorkspaceUserProfileStatsEndpoint`` applies work item filters to the subscribed count too.

The subscribed count queries ``IssueSubscriber``, and the work item filters were applied to it
unprefixed, so any filter such as ``priority`` or ``labels`` raised ``FieldError`` (500).
"""

import uuid

import pytest
from rest_framework import status

from plane.db.models import Issue, IssueLabel, IssueSubscriber, Label, Project, ProjectMember, State


@pytest.fixture
def stats_setup(workspace, create_user):
    project = Project.objects.create(name="P", identifier="P", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    state = State.objects.create(name="Todo", project=project, group="unstarted", default=True)
    for priority in ("high", "low"):
        issue = Issue.objects.create(
            name=priority, workspace=workspace, project=project, state=state, priority=priority, created_by=create_user
        )
        IssueSubscriber.objects.create(issue=issue, subscriber=create_user, project=project, workspace=workspace)
    url = f"/api/workspaces/{workspace.slug}/user-stats/{create_user.id}/"
    return url, state


@pytest.mark.contract
@pytest.mark.django_db
def test_priority_filter_narrows_subscribed_count(session_client, stats_setup):
    url, _ = stats_setup

    response = session_client.get(url)
    assert response.status_code == status.HTTP_200_OK
    assert response.data["subscribed_issues"] == 2

    response = session_client.get(url, {"priority": "high"})
    assert response.status_code == status.HTTP_200_OK
    assert response.data["subscribed_issues"] == 1


@pytest.mark.contract
@pytest.mark.django_db
def test_subscribed_issue_matching_several_labels_counts_once(session_client, stats_setup, workspace):
    url, _ = stats_setup
    issue = Issue.objects.get(name="high")
    labels = [Label.objects.create(name=name, project=issue.project, workspace=workspace) for name in ("L1", "L2")]
    for label in labels:
        IssueLabel.objects.create(issue=issue, label=label, project=issue.project, workspace=workspace)

    response = session_client.get(url, {"labels": ",".join(str(label.id) for label in labels)})

    assert response.status_code == status.HTTP_200_OK
    assert response.data["subscribed_issues"] == 1


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    "param",
    ["state", "state_group", "labels", "assignees", "subscriber", "cycle", "module", "start_date", "target_date"],
)
def test_work_item_filters_do_not_break_stats(session_client, stats_setup, create_user, param):
    url, state = stats_setup
    values = {
        "state": str(state.id),
        "state_group": "unstarted",
        "labels": str(uuid.uuid4()),
        "assignees": str(create_user.id),
        "subscriber": str(create_user.id),
        "cycle": str(uuid.uuid4()),
        "module": str(uuid.uuid4()),
        "start_date": "2026-01-01;after",
        "target_date": "2026-01-01;after",
    }

    response = session_client.get(url, {param: values[param]})

    assert response.status_code == status.HTTP_200_OK
