# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Auto-archive/close only considers live links and the project's own live states."""

from datetime import timedelta

import pytest
from django.utils import timezone

from plane.bgtasks.issue_automation_task import archive_old_issues, close_old_issues
from plane.db.models import (
    Cycle,
    CycleIssue,
    Issue,
    Module,
    ModuleIssue,
    Project,
    State,
    Workspace,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def activity_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "plane.bgtasks.issue_automation_task.issue_activity.delay",
        lambda **kwargs: calls.append(kwargs),
    )
    return calls


@pytest.fixture
def make_project(db, create_user):
    def make(slug="auto-workspace", identifier="AUTO", **kwargs):
        workspace = Workspace.objects.create(name=slug, owner=create_user, slug=slug)
        return Project.objects.create(
            name=slug,
            identifier=identifier,
            workspace=workspace,
            created_by=create_user,
            **kwargs,
        )

    return make


def _make_issue(project, state, *, days_old=40):
    issue = Issue.objects.create(
        name="Stale item",
        project=project,
        workspace=project.workspace,
        state=state,
        created_by=project.created_by,
    )
    Issue.objects.filter(pk=issue.pk).update(updated_at=timezone.now() - timedelta(days=days_old))
    issue.refresh_from_db()
    return issue


def test_close_old_issues_uses_project_scoped_cancelled_state(make_project, activity_calls):
    other_project = make_project(slug="other-workspace", identifier="OTHER")
    # Sort ahead of every state in `project`, so an unscoped
    # State.objects.filter(group="cancelled").first() would pick this one.
    other_state = State.objects.create(
        name="Other cancelled",
        project=other_project,
        workspace=other_project.workspace,
        group="cancelled",
        sequence=1000,
    )

    project = make_project(close_in=1)
    cancelled = State.objects.create(
        name="Cancelled",
        project=project,
        workspace=project.workspace,
        group="cancelled",
    )
    todo = State.objects.create(name="Todo", project=project, workspace=project.workspace, group="backlog")
    issue = _make_issue(project, todo)
    assert other_state.sequence < cancelled.sequence

    close_old_issues()

    issue.refresh_from_db()
    assert issue.state_id == cancelled.id
    assert issue.state_id != other_state.id
    assert len(activity_calls) == 1


def test_close_old_issues_falls_back_when_default_state_is_deleted(make_project, activity_calls):
    project = make_project(close_in=1)
    deleted_state = State.objects.create(
        name="Deleted cancelled",
        project=project,
        workspace=project.workspace,
        group="cancelled",
    )
    replacement = State.objects.create(
        name="Live cancelled",
        project=project,
        workspace=project.workspace,
        group="cancelled",
    )
    project.default_state = deleted_state
    project.save(update_fields=["default_state"])
    State.objects.filter(pk=deleted_state.pk).update(deleted_at=timezone.now())

    todo = State.objects.create(name="Todo", project=project, workspace=project.workspace, group="backlog")
    issue = _make_issue(project, todo)

    close_old_issues()

    issue.refresh_from_db()
    assert issue.state_id == replacement.id


def test_archive_old_issues_ignores_removed_cycle_link(make_project, create_user, activity_calls):
    project = make_project(archive_in=1)
    done = State.objects.create(name="Done", project=project, workspace=project.workspace, group="completed")
    issue = _make_issue(project, done)

    running_cycle = Cycle.objects.create(
        name="Running",
        project=project,
        workspace=project.workspace,
        owned_by=create_user,
        end_date=timezone.now() + timedelta(days=10),
    )
    link = CycleIssue.objects.create(issue=issue, cycle=running_cycle, project=project, workspace=project.workspace)
    CycleIssue.objects.filter(pk=link.pk).update(deleted_at=timezone.now())

    archive_old_issues()

    issue.refresh_from_db()
    assert issue.archived_at is not None
    assert len(activity_calls) == 1


def test_archive_old_issues_waits_for_all_live_module_links(make_project, activity_calls):
    project = make_project(archive_in=1)
    done = State.objects.create(name="Done", project=project, workspace=project.workspace, group="completed")
    issue = _make_issue(project, done)

    ended = Module.objects.create(
        name="Ended",
        project=project,
        workspace=project.workspace,
        target_date=timezone.now().date() - timedelta(days=1),
    )
    open_module = Module.objects.create(
        name="Open",
        project=project,
        workspace=project.workspace,
        target_date=timezone.now().date() + timedelta(days=10),
    )
    ModuleIssue.objects.create(issue=issue, module=ended, project=project, workspace=project.workspace)
    ModuleIssue.objects.create(issue=issue, module=open_module, project=project, workspace=project.workspace)
    # Positive control: proves the task processed this project.
    unlinked = _make_issue(project, done)

    archive_old_issues()

    issue.refresh_from_db()
    unlinked.refresh_from_db()
    assert issue.archived_at is None
    assert unlinked.archived_at is not None
    assert [call["issue_id"] for call in activity_calls] == [unlinked.id]


@pytest.mark.parametrize(
    ("setting", "group", "task"),
    [("archive_in", "completed", archive_old_issues), ("close_in", "backlog", close_old_issues)],
)
def test_archived_open_module_still_blocks_automation(make_project, activity_calls, setting, group, task):
    """Archiving an unfinished module does not release its issues to automation."""
    project = make_project(**{setting: 1})
    State.objects.create(name="Cancelled", project=project, workspace=project.workspace, group="cancelled")
    state = State.objects.create(name="Current", project=project, workspace=project.workspace, group=group)
    issue = _make_issue(project, state)
    unlinked = _make_issue(project, state)
    module = Module.objects.create(
        name="Archived", project=project, workspace=project.workspace, archived_at=timezone.now()
    )
    ModuleIssue.objects.create(issue=issue, module=module, project=project, workspace=project.workspace)

    task()

    issue.refresh_from_db()
    assert issue.archived_at is None
    assert issue.state_id == state.id
    assert [call["issue_id"] for call in activity_calls] == [unlinked.id]


def test_archive_old_issues_logs_once_when_multiple_modules_ended(make_project, activity_calls):
    project = make_project(archive_in=1)
    done = State.objects.create(name="Done", project=project, workspace=project.workspace, group="completed")
    issue = _make_issue(project, done)

    for name in ("First", "Second"):
        module = Module.objects.create(
            name=name,
            project=project,
            workspace=project.workspace,
            target_date=timezone.now().date() - timedelta(days=1),
        )
        ModuleIssue.objects.create(issue=issue, module=module, project=project, workspace=project.workspace)

    archive_old_issues()

    issue.refresh_from_db()
    assert issue.archived_at is not None
    assert len(activity_calls) == 1
