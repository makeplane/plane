# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

"""Auto close: a project's own period wins; a project at 0 takes the workspace period."""

from datetime import timedelta

import pytest
from django.utils import timezone

from plane.bgtasks.issue_automation_task import close_old_issues
from plane.db.models import Issue, Project, ProjectMember, State
from plane.utils.workflow_settings import set_workspace_override


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Close", identifier="CLS", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def states(project):
    return {
        group: State.objects.create(name=group, color="#000000", group=group, project=project)
        for group in ("backlog", "unstarted", "started", "completed", "cancelled")
    }


def _untouched_for(issue, months):
    Issue.objects.filter(pk=issue.pk).update(updated_at=timezone.now() - timedelta(days=months * 30 + 1))


def _state_of(issue):
    issue.refresh_from_db()
    return issue.state.group


@pytest.mark.contract
@pytest.mark.django_db
def test_a_project_with_its_own_period_keeps_it_over_the_workspace_period(project, states, workspace, create_user):
    set_workspace_override(workspace, "auto_close", 6, create_user)
    project.close_in = 3
    project.default_state = states["cancelled"]
    project.save()
    item = Issue.objects.create(name="I", project=project, state=states["started"])
    _untouched_for(item, 4)

    close_old_issues()

    # 4 months is past the project's 3, so it closes; the workspace's 6 would have kept it open
    assert _state_of(item) == "cancelled"


@pytest.mark.contract
@pytest.mark.django_db
def test_a_project_at_zero_takes_the_workspace_period(project, states, workspace, create_user):
    set_workspace_override(workspace, "auto_close", 6, create_user)
    project.close_in = 0
    project.default_state = states["cancelled"]
    project.save()
    item = Issue.objects.create(name="I", project=project, state=states["started"])
    _untouched_for(item, 7)

    close_old_issues()

    assert _state_of(item) == "cancelled"


@pytest.mark.contract
@pytest.mark.django_db
def test_a_project_at_zero_stays_open_when_no_period_is_set(project, states):
    project.close_in = 0
    project.default_state = states["cancelled"]
    project.save()
    item = Issue.objects.create(name="I", project=project, state=states["started"])
    _untouched_for(item, 24)

    close_old_issues()

    assert _state_of(item) == "started"
