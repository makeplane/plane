# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

"""A project's work item figures, read by the project dashboard."""

from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone
from rest_framework import status

from plane.billing.models import FeatureFlag, Plan
from plane.db.models import Issue, Project, ProjectMember, State, User, Workspace


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Dashboard", identifier="DSH", workspace=workspace, created_by=create_user, timezone="Asia/Tehran"
    )
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def states(project):
    return {
        group: State.objects.create(name=group, group=group, project=project, workspace=project.workspace)
        for group in ("backlog", "unstarted", "started", "completed", "cancelled")
    }


def _url(project, slug=None):
    return f"/api/workspaces/{slug or project.workspace.slug}/projects/{project.id}/dashboard/"


def _issue(project, state, **fields):
    return Issue.objects.create(name="item", project=project, state=state, **fields)


@pytest.mark.django_db
def test_counts_by_state_group_and_priority(session_client, project, states):
    _issue(project, states["backlog"], priority="urgent")
    _issue(project, states["unstarted"], priority="high")
    _issue(project, states["started"])
    _issue(project, states["completed"])
    _issue(project, states["cancelled"])

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["total"] == 5
    for group in ("backlog", "unstarted", "started", "completed", "cancelled"):
        assert response.data[group] == 1
    assert response.data["priority"] == {"urgent": 1, "high": 1, "medium": 0, "low": 0, "none": 3}


@pytest.mark.django_db
def test_progress_leaves_cancelled_out_and_rounds_half_up(session_client, project, states):
    _issue(project, states["completed"])
    for _ in range(7):
        _issue(project, states["unstarted"])
    for _ in range(2):
        _issue(project, states["cancelled"])

    response = session_client.get(_url(project))

    assert response.data["progress"] == 13


@pytest.mark.django_db
def test_all_cancelled_has_zero_progress(session_client, project, states):
    _issue(project, states["cancelled"])
    _issue(project, states["cancelled"])

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["progress"] == 0


@pytest.mark.django_db
def test_item_without_state_counts_as_backlog(session_client, project, states):
    issue = _issue(project, states["started"])
    Issue.objects.filter(pk=issue.pk).update(state=None)

    response = session_client.get(_url(project))

    assert response.data["total"] == 1
    assert response.data["backlog"] == 1


@pytest.mark.django_db
def test_overdue_uses_project_today_and_open_items_only(session_client, project, states):
    today = timezone.now().astimezone(ZoneInfo("Asia/Tehran")).date()
    yesterday = today - timedelta(days=1)
    _issue(project, states["started"], target_date=yesterday)
    _issue(project, states["started"], target_date=today)
    _issue(project, states["started"], target_date=today + timedelta(days=1))
    _issue(project, states["completed"], target_date=yesterday)
    _issue(project, states["cancelled"], target_date=yesterday)

    response = session_client.get(_url(project))

    assert response.data["overdue"] == 1


@pytest.mark.django_db
def test_guest_without_view_all_counts_only_own_items(session_client, project, states, create_user):
    other = User.objects.create(email="other@plane.so", username="other")
    ProjectMember.objects.filter(project=project, member=create_user).update(role=5)
    own = _issue(project, states["started"])
    theirs = _issue(project, states["started"])
    Issue.objects.filter(pk=own.pk).update(created_by=create_user)
    Issue.objects.filter(pk=theirs.pk).update(created_by=other)

    assert session_client.get(_url(project)).data["total"] == 1

    Project.objects.filter(pk=project.pk).update(guest_view_all_features=True)

    assert session_client.get(_url(project)).data["total"] == 2


@pytest.mark.django_db
def test_project_of_another_workspace_is_refused(session_client, project, create_user):
    elsewhere = Workspace.objects.create(name="Elsewhere", slug="elsewhere", owner=create_user)
    foreign = Project.objects.create(name="Foreign", identifier="FRN", workspace=elsewhere, created_by=create_user)

    response = session_client.get(_url(foreign, slug=project.workspace.slug))

    assert response.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND)


@pytest.fixture
def dashboard_flag(project):
    """The dashboard flag, active, with the free plan that the workspace resolves to.

    Created after the plan so the default grant signal does not add a grant on its own.
    """
    Plan.objects.create(code="free", name="Free", is_active=True)
    return FeatureFlag.objects.create(
        code="project_dashboard", name="Project dashboard", limit_type="boolean", is_active=True
    )


@pytest.mark.django_db
def test_refused_when_the_plan_does_not_grant_the_flag(session_client, project, dashboard_flag):
    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["code"] == "feature_not_in_plan"
