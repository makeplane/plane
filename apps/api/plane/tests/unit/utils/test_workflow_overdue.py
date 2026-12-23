# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Rules about work items past their due date.

A due date is a day: the deadline is the end of it in the project's timezone.
"""

from datetime import date, datetime, timedelta, timezone as dt_timezone

import pytest

from plane.db.models import Issue, Notification, ProjectMember, WorkflowRun
from plane.utils.workflow_rules import actions, engine

from .workflow_factories import make_issue, make_project, make_rule, make_user, notify

DUE = date(2026, 3, 10)
# the end of the due date in a UTC project
DEADLINE = datetime(2026, 3, 11, tzinfo=dt_timezone.utc)
LONG_AGO = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)


def _at(hours):
    return DEADLINE + timedelta(hours=hours)


@pytest.fixture(autouse=True)
def quiet_tasks(monkeypatch):
    from celery.app.task import Task

    monkeypatch.setattr(Task, "delay", lambda self, *args, **kwargs: None)


@pytest.fixture
def people(db, workspace, create_user):
    project = make_project(workspace, create_user, timezone="UTC")
    ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=20)
    return {
        "project": project,
        "admin": create_user,
        "manager": make_user(workspace, project, role=18),
        "assignee": make_user(workspace, project),
    }


@pytest.fixture
def rules(db):
    return {
        "early": make_rule(
            "work_item.overdue", {"from_hours": 24, "to_hours": 72}, [notify("assignees")], enabled_at=LONG_AGO
        ),
        "late": make_rule(
            "work_item.overdue",
            {"from_hours": 72, "to_hours": None},
            [notify("assignees", "project_managers")],
            enabled_at=LONG_AGO,
        ),
    }


def _issue(people, group="started", **fields):
    fields.setdefault("target_date", DUE)
    return make_issue(people["project"], group, [people["assignee"]], **fields)


def _received(people):
    names = {people[name].pk: name for name in ("admin", "manager", "assignee")}
    return sorted(names[note.receiver_id] for note in Notification.objects.all())


@pytest.mark.unit
def test_less_than_a_day_late_says_nothing(people, rules):
    _issue(people)

    assert engine.run_overdue(_at(23)) == 0


@pytest.mark.unit
def test_between_one_and_three_days_only_the_assignee_hears(people, rules):
    _issue(people)

    assert engine.run_overdue(_at(30)) == 1
    assert _received(people) == ["assignee"]
    assert WorkflowRun.objects.get().rule_id == rules["early"].pk


@pytest.mark.unit
def test_over_three_days_the_managers_hear_too(people, rules):
    _issue(people)

    assert engine.run_overdue(_at(80)) == 1
    assert _received(people) == ["admin", "assignee", "manager"]
    assert WorkflowRun.objects.get().rule_id == rules["late"].pk


@pytest.mark.unit
def test_each_level_speaks_once(people, rules):
    _issue(people)

    engine.run_overdue(_at(30))
    assert engine.run_overdue(_at(31)) == 0
    assert engine.run_overdue(_at(73)) == 1
    assert engine.run_overdue(_at(200)) == 0


@pytest.mark.unit
def test_a_new_due_date_starts_over(people, rules):
    issue = _issue(people)
    engine.run_overdue(_at(30))

    Issue.objects.filter(pk=issue.pk).update(target_date=DUE + timedelta(days=10))

    assert engine.run_overdue(_at(30) + timedelta(days=10)) == 1


@pytest.mark.unit
def test_switching_a_rule_on_does_not_reach_back(people, rules):
    _issue(people)
    for rule in rules.values():
        type(rule).objects.filter(pk=rule.pk).update(enabled_at=_at(100))

    assert engine.run_overdue(_at(101)) == 0


@pytest.mark.unit
def test_a_mark_reached_after_switching_on_counts(people, rules):
    _issue(people)
    for rule in rules.values():
        type(rule).objects.filter(pk=rule.pk).update(enabled_at=_at(10))

    assert engine.run_overdue(_at(30)) == 1


@pytest.mark.unit
@pytest.mark.parametrize("group", ["completed", "cancelled"])
def test_a_closed_work_item_is_not_late(people, rules, group):
    _issue(people, group)

    assert engine.run_overdue(_at(30)) == 0


@pytest.mark.unit
@pytest.mark.parametrize("fields", [{"is_draft": True}, {"archived_at": DUE}, {"target_date": None}])
def test_drafts_archived_and_undated_work_is_left_alone(people, rules, fields):
    _issue(people, **fields)

    assert engine.run_overdue(_at(30)) == 0


@pytest.mark.unit
def test_the_deadline_follows_the_projects_timezone(people, rules):
    type(people["project"]).objects.filter(pk=people["project"].pk).update(timezone="Asia/Tehran")
    issue = _issue(people)

    deadline = engine.deadline(Issue.issue_objects.select_related("project").get(pk=issue.pk))

    # midnight in Tehran is 20:30 UTC the evening before
    assert deadline.astimezone(dt_timezone.utc) == datetime(2026, 3, 10, 20, 30, tzinfo=dt_timezone.utc)
    assert engine.run_overdue(datetime(2026, 3, 11, 20, 0, tzinfo=dt_timezone.utc)) == 0
    assert engine.run_overdue(datetime(2026, 3, 11, 21, 0, tzinfo=dt_timezone.utc)) == 1


@pytest.mark.unit
def test_one_failing_work_item_does_not_stop_the_others(people, rules, monkeypatch):
    broken, fine = _issue(people), _issue(people)
    original = actions.execute

    def execute(action, rule, issue):
        if issue.pk == broken.pk:
            raise RuntimeError("boom")
        return original(action, rule, issue)

    monkeypatch.setattr(actions, "execute", execute)

    assert engine.run_overdue(_at(30)) == 2
    assert WorkflowRun.objects.get(issue=broken).status == "failed"
    assert WorkflowRun.objects.get(issue=fine).status == "success"


@pytest.mark.unit
def test_the_beat_runs_the_check_every_hour():
    from plane.celery import app

    entry = app.conf.beat_schedule["run-overdue-workflow-rules"]

    assert entry["task"] == "plane.bgtasks.workflow_rule_task.run_overdue_rules"
    assert entry["schedule"].hour == set(range(24))
