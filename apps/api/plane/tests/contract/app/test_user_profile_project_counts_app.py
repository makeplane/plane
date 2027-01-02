# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The per-project counts of ``WorkspaceUserProfileEndpoint`` match the work items of the user.

They joined every assignee row of every work item, so a removed assignee still counted, a
work item with several assignees counted several times, and deleted or intake work items
were included. The overview cards (``WorkspaceUserProfileStatsEndpoint``) did not agree.
"""

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import Issue, IssueAssignee, Project, ProjectMember, State, User, WorkspaceMember


@pytest.fixture
def teammate(workspace):
    user = User.objects.create(email="teammate@plane.so", username="teammate")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.fixture
def project(workspace, create_user, teammate):
    project = Project.objects.create(name="P", identifier="P", workspace=workspace, created_by=create_user)
    for user, role in ((create_user, 20), (teammate, 15)):
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
    return project


@pytest.fixture
def states(project):
    return {
        group: State.objects.create(name=group, project=project, group=group)
        for group in ("unstarted", "completed", "triage")
    }


def _issue(project, state, author, assignees=(), **fields):
    issue = Issue(name="Work item", project=project, state=state, **fields)
    issue.save(created_by_id=author.id)
    for assignee in assignees:
        IssueAssignee.objects.create(issue=issue, assignee=assignee, project=project)
    return issue


def _counts(client, workspace, user):
    response = client.get(f"/api/workspaces/{workspace.slug}/user-profile/{user.id}/")
    assert response.status_code == status.HTTP_200_OK
    (project,) = response.data["project_data"]
    return {key: project[f"{key}_issues"] for key in ("created", "assigned", "completed", "pending")}


@pytest.mark.contract
@pytest.mark.django_db
def test_work_item_with_several_assignees_counts_once(
    session_client, workspace, project, states, create_user, teammate
):
    _issue(project, states["unstarted"], create_user, [create_user, teammate])
    _issue(project, states["completed"], create_user, [create_user, teammate])

    assert _counts(session_client, workspace, create_user) == {
        "created": 2,
        "assigned": 2,
        "completed": 1,
        "pending": 1,
    }


@pytest.mark.contract
@pytest.mark.django_db
def test_removed_assignee_is_not_counted(session_client, workspace, project, states, create_user, teammate):
    for state in ("unstarted", "completed"):
        issue = _issue(project, states[state], create_user, [teammate])
        IssueAssignee.objects.filter(issue=issue).delete()
    # Unassigned, then assigned again
    again = _issue(project, states["unstarted"], create_user, [teammate])
    IssueAssignee.objects.filter(issue=again).delete()
    IssueAssignee.objects.create(issue=again, assignee=teammate, project=project)

    assert _counts(session_client, workspace, teammate) == {
        "created": 0,
        "assigned": 1,
        "completed": 0,
        "pending": 1,
    }


@pytest.mark.contract
@pytest.mark.django_db
def test_counts_match_the_overview_cards(session_client, workspace, project, states, create_user):
    _issue(project, states["unstarted"], create_user, [create_user])
    _issue(project, states["triage"], create_user, [create_user])
    _issue(project, states["unstarted"], create_user, [create_user], is_draft=True)
    _issue(project, states["completed"], create_user, [create_user], archived_at=timezone.now().date())
    # Auto-close moves work items with bulk_update, which leaves completed_at empty
    closed = _issue(project, states["completed"], create_user, [create_user])
    Issue.objects.filter(pk=closed.pk).update(completed_at=None)
    # The assignee row outlives the work item until the background task removes it
    _issue(project, states["unstarted"], create_user, [create_user], deleted_at=timezone.now())

    counts = _counts(session_client, workspace, create_user)
    stats = session_client.get(f"/api/workspaces/{workspace.slug}/user-stats/{create_user.id}/").data

    assert counts == {"created": 2, "assigned": 2, "completed": 1, "pending": 1}
    assert counts == {key: stats[f"{key}_issues"] for key in counts}
