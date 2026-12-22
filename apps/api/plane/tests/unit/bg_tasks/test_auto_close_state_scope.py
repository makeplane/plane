# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Auto-close moves work items only to a cancelled state of their own project."""

from datetime import timedelta

import pytest
from django.utils import timezone

from plane.bgtasks import issue_automation_task
from plane.bgtasks.issue_automation_task import close_old_issues
from plane.db.models import Issue, Project, State, Workspace

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def activity(mocker):
    # The task logs and swallows every exception; surface them here instead.
    mocker.patch.object(issue_automation_task, "log_exception", side_effect=lambda e: pytest.fail(repr(e)))
    return mocker.patch.object(issue_automation_task.issue_activity, "delay")


@pytest.fixture
def other_cancelled(db, create_user):
    """A cancelled state in another workspace that sorts before every other state."""
    workspace = Workspace.objects.create(name="Other", owner=create_user, slug="other-workspace")
    project = Project.objects.create(name="Other", identifier="OTH", workspace=workspace)
    return State.objects.create(name="Cancelled", group="cancelled", sequence=1, project=project)


@pytest.fixture
def project(workspace, create_user):
    return Project.objects.create(
        name="Mine", identifier="MINE", workspace=workspace, created_by=create_user, close_in=1
    )


@pytest.fixture
def backlog(project):
    return State.objects.create(name="Backlog", group="backlog", default=True, project=project)


@pytest.fixture
def cancelled(project, backlog):
    return State.objects.create(name="Cancelled", group="cancelled", project=project)


@pytest.fixture
def stale_issue(project, backlog):
    issue = Issue.objects.create(name="Stale", project=project, state=backlog)
    Issue.objects.filter(pk=issue.pk).update(updated_at=timezone.now() - timedelta(days=60))
    return issue


def _state_after_close(issue):
    close_old_issues()
    issue.refresh_from_db()
    return issue.state_id


def test_no_default_state_uses_own_cancelled_state(other_cancelled, cancelled, stale_issue):
    assert _state_after_close(stale_issue) == cancelled.id


def test_default_state_of_another_project_is_not_used(project, other_cancelled, cancelled, stale_issue):
    # .update() skips the serializer check, like a value stored before it existed.
    Project.objects.filter(pk=project.pk).update(default_state=other_cancelled)

    assert _state_after_close(stale_issue) == cancelled.id


def test_project_without_a_close_state_is_skipped(other_cancelled, backlog, stale_issue, activity):
    assert _state_after_close(stale_issue) == backlog.id
    activity.assert_not_called()


def test_own_default_state_is_used(project, cancelled, stale_issue):
    chosen = State.objects.create(name="Won't do", group="cancelled", project=project)
    Project.objects.filter(pk=project.pk).update(default_state=chosen)

    assert _state_after_close(stale_issue) == chosen.id


def test_deleted_default_state_is_not_used(project, cancelled, stale_issue):
    deleted = State.objects.create(name="Won't do", group="cancelled", project=project, deleted_at=timezone.now())
    Project.objects.filter(pk=project.pk).update(default_state=deleted)

    assert _state_after_close(stale_issue) == cancelled.id


@pytest.mark.parametrize("group", ["backlog", "unstarted", "started", "completed"])
def test_default_state_that_is_not_cancelled_is_not_used(project, cancelled, stale_issue, group):
    other_group = State.objects.create(name="Other group", group=group, project=project)
    Project.objects.filter(pk=project.pk).update(default_state=other_group)

    assert _state_after_close(stale_issue) == cancelled.id


def test_open_default_state_without_a_cancelled_state_is_skipped(project, backlog, stale_issue, activity):
    todo = State.objects.create(name="Todo", group="unstarted", project=project)
    Project.objects.filter(pk=project.pk).update(default_state=todo)

    assert _state_after_close(stale_issue) == backlog.id
    activity.assert_not_called()
