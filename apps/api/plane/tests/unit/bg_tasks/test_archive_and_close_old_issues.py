# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Auto-archive and auto-close: which work items they pick."""

from datetime import timedelta

import pytest
from django.utils import timezone

from plane.bgtasks import issue_automation_task
from plane.bgtasks.issue_automation_task import archive_old_issues, close_old_issues
from plane.db.models import (
    Cycle,
    CycleIssue,
    Intake,
    IntakeIssue,
    Issue,
    Module,
    ModuleIssue,
    Project,
    State,
)

pytestmark = pytest.mark.unit


@pytest.fixture
def activity(mocker, mock_celery):
    # mock_celery swallows the soft-delete cascade that removing a link queues.
    return mocker.patch.object(issue_automation_task.issue_activity, "delay")


@pytest.fixture
def make_project(db, workspace, create_user):
    def make(identifier, **fields):
        project = Project.objects.create(
            name=identifier, identifier=identifier, workspace=workspace, created_by=create_user, **fields
        )
        for name, group, sequence in (
            ("Backlog", "backlog", 15000),
            ("Done", "completed", 45000),
            ("Cancelled", "cancelled", 55000),
        ):
            State.objects.create(
                name=name,
                group=group,
                sequence=sequence,
                project=project,
                workspace=workspace,
                default=group == "backlog",
            )
        return project

    return make


def _state(project, group):
    return State.objects.get(project=project, group=group)


def _stale_issue(project, group, days=400):
    issue = Issue.objects.create(
        name="Stale", project=project, workspace=project.workspace, state=_state(project, group)
    )
    Issue.objects.filter(pk=issue.pk).update(updated_at=timezone.now() - timedelta(days=days))
    return issue


def _cycle(project, end_in_days):
    end = None if end_in_days is None else timezone.now() + timedelta(days=end_in_days)
    return Cycle.objects.create(
        name="Cycle",
        project=project,
        workspace=project.workspace,
        owned_by=project.workspace.owner,
        start_date=timezone.now() - timedelta(days=500),
        end_date=end,
    )


def _module(project, target_in_days):
    target = None if target_in_days is None else (timezone.now() + timedelta(days=target_in_days)).date()
    return Module.objects.create(
        name=f"Module {target_in_days}", project=project, workspace=project.workspace, target_date=target
    )


def _add_to_cycle(issue, cycle):
    return CycleIssue.objects.create(issue=issue, cycle=cycle, project=issue.project, workspace=issue.workspace)


def _add_to_module(issue, module):
    return ModuleIssue.objects.create(issue=issue, module=module, project=issue.project, workspace=issue.workspace)


# (cycle end in days or None for no cycle, module target dates in days, link removed, expected to be picked)
LINK_CASES = [
    pytest.param(None, [], False, True, id="no-cycle-or-module"),
    pytest.param(-10, [], False, True, id="ended-cycle"),
    pytest.param(10, [], False, False, id="running-cycle"),
    pytest.param(10, [], True, True, id="removed-from-running-cycle"),
    pytest.param(None, [None], False, False, id="module-without-target-date"),
    pytest.param(None, [None], True, True, id="removed-from-module-without-target-date"),
    pytest.param(None, [-10], False, True, id="ended-module"),
    pytest.param(None, [-10, None], False, False, id="ended-and-open-module"),
]


def _link(issue, cycle_end, module_targets, removed):
    links = []
    if cycle_end is not None:
        links.append(_add_to_cycle(issue, _cycle(issue.project, cycle_end)))
    for target in module_targets:
        links.append(_add_to_module(issue, _module(issue.project, target)))
    if removed:
        for link in links:
            link.delete()


class TestPickedWorkItems:
    @pytest.mark.parametrize("cycle_end, module_targets, removed, picked", LINK_CASES)
    def test_archive(self, make_project, activity, cycle_end, module_targets, removed, picked):
        project = make_project("MINE", archive_in=1)
        issue = _stale_issue(project, "completed")
        _link(issue, cycle_end, module_targets, removed)

        archive_old_issues()

        issue.refresh_from_db()
        assert (issue.archived_at is not None) is picked
        assert activity.call_count == int(picked)

    @pytest.mark.parametrize("cycle_end, module_targets, removed, picked", LINK_CASES)
    def test_close(self, make_project, activity, cycle_end, module_targets, removed, picked):
        project = make_project("MINE", close_in=1)
        issue = _stale_issue(project, "backlog")
        _link(issue, cycle_end, module_targets, removed)

        close_old_issues()

        issue.refresh_from_db()
        assert (issue.state_id == _state(project, "cancelled").id) is picked
        assert activity.call_count == int(picked)

    def test_archives_a_work_item_in_two_ended_modules_once(self, make_project, activity):
        project = make_project("MINE", archive_in=1)
        issue = _stale_issue(project, "completed")
        _link(issue, None, [-10, -20], False)

        archive_old_issues()

        assert activity.call_count == 1

    def test_archives_a_work_item_with_two_accepted_intake_entries_once(self, make_project, activity):
        project = make_project("MINE", archive_in=1)
        issue = _stale_issue(project, "completed")
        for name in ["first", "second"]:
            intake = Intake.objects.create(project=project, name=name)
            IntakeIssue.objects.create(project=project, intake=intake, issue=issue, status=1)

        archive_old_issues()

        assert activity.call_count == 1

    def test_leaves_recently_updated_and_other_group_work_items_alone(self, make_project, activity):
        project = make_project("MINE", archive_in=1, close_in=1)
        fresh = _stale_issue(project, "completed", days=5)
        open_item = _stale_issue(project, "backlog", days=5)

        archive_old_issues()
        close_old_issues()

        fresh.refresh_from_db()
        open_item.refresh_from_db()
        assert fresh.archived_at is None
        assert open_item.state_id == _state(project, "backlog").id
        activity.assert_not_called()
