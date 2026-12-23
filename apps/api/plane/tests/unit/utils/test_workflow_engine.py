# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Rules started by a state change, and what their actions do."""

import json

import pytest

from plane.bgtasks.issue_activities_task import issue_activity
from plane.db.models import (
    NOTIFICATION_CHANNEL_SMS,
    Issue,
    Notification,
    NotificationChannelLog,
    ProjectMember,
    State,
    UserNotificationChannel,
    WorkflowRuleOptOut,
    WorkflowRun,
)
from plane.utils.workflow_rules import engine

from .workflow_factories import make_issue, make_project, make_rule, make_user, notify, relate, state_of

COMPLETE_DUPLICATE = {"type": "complete_duplicate", "config": {}}


@pytest.fixture
def queued(monkeypatch):
    """Record the tasks the engine hands to Celery instead of sending them."""
    from celery.app.task import Task

    calls = []
    monkeypatch.setattr(Task, "delay", lambda self, *args, **kwargs: calls.append((self.name, args, kwargs)))
    return calls


@pytest.fixture
def project(db, workspace, create_user, queued):
    project = make_project(workspace, create_user)
    ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=20)
    return project


@pytest.fixture
def rule(db):
    return make_rule("work_item.state_changed", {"state_group": "completed"}, [COMPLETE_DUPLICATE])


def _pair(project):
    done, open_ = make_issue(project, "completed"), make_issue(project, "started")
    relate(done, open_)
    return done, open_


def _group(issue):
    return Issue.objects.get(pk=issue.pk).state.group


@pytest.mark.unit
def test_completing_one_of_a_pair_completes_the_other(project, rule):
    done, open_ = _pair(project)

    assert engine.run_state_changed(done.pk, 1) == 1

    open_.refresh_from_db()
    assert open_.state.group == "completed"
    assert open_.completed_at is not None
    run = WorkflowRun.objects.get()
    assert (run.status, run.issue_id) == ("success", done.pk)


@pytest.mark.unit
def test_the_change_is_logged_as_the_system_and_starts_no_rule(project, rule, queued):
    done, open_ = _pair(project)

    engine.run_state_changed(done.pk, 1)

    [(_, _, kwargs)] = [call for call in queued if call[0].endswith("issue_activity")]
    assert kwargs["issue_id"] == str(open_.pk)
    assert kwargs["run_rules"] is False
    from plane.db.models import User

    actor = User.objects.get(pk=kwargs["actor_id"])
    assert (actor.is_bot, actor.display_name) == (True, "سیستم")


@pytest.mark.unit
def test_the_relation_read_from_the_other_side_works_too(project, rule):
    done, open_ = make_issue(project, "completed"), make_issue(project, "started")
    relate(open_, done)

    engine.run_state_changed(done.pk, 1)

    assert _group(open_) == "completed"


@pytest.mark.unit
def test_a_relation_stored_both_ways_is_still_one_partner(project, rule):
    done, open_ = _pair(project)
    relate(open_, done)

    engine.run_state_changed(done.pk, 1)

    assert _group(open_) == "completed"


@pytest.mark.unit
@pytest.mark.parametrize("third_on", ["the completed one", "the partner"])
def test_a_second_duplicate_means_no_automatic_change(project, rule, third_on):
    done, open_ = _pair(project)
    relate(done if third_on == "the completed one" else open_, make_issue(project, "started"))

    assert engine.run_state_changed(done.pk, 1) == 0

    assert _group(open_) == "started"
    assert not WorkflowRun.objects.exists()


@pytest.mark.unit
def test_a_removed_relation_is_ignored(project, rule):
    done, open_ = make_issue(project, "completed"), make_issue(project, "started")
    relation = relate(done, open_)
    type(relation).objects.filter(pk=relation.pk).update(deleted_at=done.created_at)

    assert engine.run_state_changed(done.pk, 1) == 0
    assert _group(open_) == "started"


@pytest.mark.unit
def test_a_blocked_partner_is_left_alone(project, rule, monkeypatch):
    done, open_ = _pair(project)
    relate(open_, make_issue(project, "started"), "blocked_by")
    monkeypatch.setattr("plane.utils.issue_blocking.task_blocking_rejection", lambda workspace: None)

    engine.run_state_changed(done.pk, 1)

    assert _group(open_) == "started"
    assert WorkflowRun.objects.get().status == "skipped"


@pytest.mark.unit
def test_a_partner_already_cancelled_is_left_alone(project, rule):
    done, other = make_issue(project, "completed"), make_issue(project, "cancelled")
    relate(done, other)

    engine.run_state_changed(done.pk, 1)

    assert _group(other) == "cancelled"
    assert WorkflowRun.objects.get().status == "skipped"


@pytest.mark.unit
def test_a_partner_project_without_a_done_state_is_reported(project, rule, workspace, create_user):
    elsewhere = make_project(workspace, create_user)
    done, other = make_issue(project, "completed"), make_issue(elsewhere, "started")
    relate(done, other)
    State.objects.filter(project=elsewhere, group="completed").delete()

    engine.run_state_changed(done.pk, 1)

    run = WorkflowRun.objects.get()
    assert run.status == "skipped"
    assert run.detail


@pytest.mark.unit
def test_a_partner_with_open_sub_items_is_left_alone(project, rule):
    done, open_ = _pair(project)
    make_issue(project, "started", parent=open_)

    engine.run_state_changed(done.pk, 1)

    # completing it by hand is refused, so the engine does not do it either
    assert _group(open_) == "started"
    assert WorkflowRun.objects.get().status == "skipped"


@pytest.mark.unit
def test_the_parent_of_the_partner_follows(project, rule):
    done, open_ = _pair(project)
    parent = make_issue(project, "started")
    Issue.objects.filter(pk=open_.pk).update(parent=parent)

    engine.run_state_changed(done.pk, 1)

    assert _group(parent) == "completed"


@pytest.mark.unit
def test_one_change_runs_a_rule_once(project, rule):
    done, _ = _pair(project)

    assert engine.run_state_changed(done.pk, 1) == 1
    assert engine.run_state_changed(done.pk, 1) == 0
    assert WorkflowRun.objects.count() == 1


@pytest.mark.unit
def test_a_rule_that_is_off_does_nothing(project, rule):
    type(rule).objects.filter(pk=rule.pk).update(is_enabled=False)
    done, open_ = _pair(project)

    assert engine.run_state_changed(done.pk, 1) == 0
    assert _group(open_) == "started"


@pytest.mark.unit
def test_another_state_group_does_not_match(project, rule):
    started = make_issue(project, "started")
    relate(started, make_issue(project, "started"))

    assert engine.run_state_changed(started.pk, 1) == 0


@pytest.mark.unit
def test_a_workspace_that_opted_out_is_skipped(project, rule, workspace):
    WorkflowRuleOptOut.objects.create(rule=rule, workspace=workspace)
    done, open_ = _pair(project)

    assert engine.run_state_changed(done.pk, 1) == 0
    assert _group(open_) == "started"


@pytest.mark.unit
def test_a_workspace_without_the_feature_is_skipped(project, rule, monkeypatch):
    monkeypatch.setattr(engine, "feature_gate_rejection", lambda workspace, code: {"code": "feature_not_in_plan"})
    done, _ = _pair(project)

    assert engine.run_state_changed(done.pk, 1) == 0


@pytest.mark.unit
def test_a_locked_workspace_is_skipped(project, rule, monkeypatch):
    monkeypatch.setattr(engine, "workspace_access_state", lambda workspace: "locked")
    done, _ = _pair(project)

    assert engine.run_state_changed(done.pk, 1) == 0


@pytest.mark.unit
def test_a_draft_is_not_touched(project, rule):
    done = make_issue(project, "completed", is_draft=True)

    assert engine.run_state_changed(done.pk, 1) == 0


@pytest.mark.unit
def test_the_priority_condition(project, workspace, create_user):
    make_rule(
        "work_item.state_changed",
        {"state_group": "completed"},
        [notify("assignees")],
        conditions=[{"type": "priority", "config": {"priorities": ["urgent"]}}],
    )
    someone = make_user(workspace, project)

    assert engine.run_state_changed(make_issue(project, "completed", [someone], priority="low").pk, 1) == 0
    assert engine.run_state_changed(make_issue(project, "completed", [someone], priority="urgent").pk, 1) == 1


@pytest.mark.unit
def test_notify_reaches_each_person_once(project, workspace, create_user):
    make_rule(
        "work_item.state_changed",
        {"state_group": "completed"},
        [notify("assignees", "project_managers", "workspace_admins")],
    )
    member = make_user(workspace, project)
    manager = make_user(workspace, project, role=18)
    gone = make_user(workspace, project)
    ProjectMember.objects.filter(member=gone).update(is_active=False)
    bot = make_user(workspace, project, is_bot=True)
    issue = make_issue(project, "completed", [member, gone, bot, create_user])

    engine.run_state_changed(issue.pk, 1)

    received = [note.receiver_id for note in Notification.objects.all()]
    assert sorted(received) == sorted([member.pk, manager.pk, create_user.pk])
    note = Notification.objects.filter(receiver=member).get()
    assert (note.sender, note.entity_name, note.entity_identifier) == ("in_app:workflow", "issue", issue.pk)
    assert note.data["issue"]["id"] == str(issue.pk)
    assert note.data["issue_activity"]["field"] == "workflow"
    assert note.data["issue_activity"]["new_value"]


@pytest.mark.unit
def test_sms_goes_only_to_those_who_switched_it_on(project, workspace):
    make_rule(
        "work_item.state_changed",
        {"state_group": "completed"},
        [notify("assignees", channels=["sms"])],
    )
    ready = make_user(workspace, project, mobile_number="09120000000")
    UserNotificationChannel.objects.create(user=ready, channel=NOTIFICATION_CHANNEL_SMS, is_enabled=True)
    switched_off = make_user(workspace, project, mobile_number="09120000001")
    UserNotificationChannel.objects.create(user=switched_off, channel=NOTIFICATION_CHANNEL_SMS, is_enabled=False)
    no_number = make_user(workspace, project)
    UserNotificationChannel.objects.create(user=no_number, channel=NOTIFICATION_CHANNEL_SMS, is_enabled=True)

    engine.run_state_changed(make_issue(project, "completed", [ready, switched_off, no_number]).pk, 1)

    log = NotificationChannelLog.objects.get()
    assert (log.receiver_id, log.channel, log.event, log.workspace_id) == (
        ready.pk,
        NOTIFICATION_CHANNEL_SMS,
        "workflow_rule",
        workspace.pk,
    )
    assert log.data["text"]
    assert not Notification.objects.exists()


@pytest.mark.unit
def test_external_channels_follow_their_feature(project, workspace, monkeypatch):
    make_rule("work_item.state_changed", {"state_group": "completed"}, [notify("assignees", channels=["sms"])])
    monkeypatch.setattr(
        "plane.utils.workflow_rules.actions.external_notification_channels_rejection",
        lambda workspace: {"code": "feature_not_in_plan"},
    )
    ready = make_user(workspace, project, mobile_number="09120000000")
    UserNotificationChannel.objects.create(user=ready, channel=NOTIFICATION_CHANNEL_SMS, is_enabled=True)

    engine.run_state_changed(make_issue(project, "completed", [ready]).pk, 1)

    assert not NotificationChannelLog.objects.exists()


def _log_state_change(project, issue, user, **extra):
    issue_activity(
        type="issue.activity.updated",
        requested_data=json.dumps({"state_id": str(state_of(project, "completed").pk)}),
        current_instance=json.dumps({"state_id": str(state_of(project, "started").pk)}),
        issue_id=str(issue.pk),
        actor_id=str(user.pk),
        project_id=str(project.pk),
        epoch=42,
        **extra,
    )


@pytest.mark.unit
def test_a_logged_state_change_queues_the_rules(project, create_user, queued):
    issue = make_issue(project, "completed")

    _log_state_change(project, issue, create_user)

    assert ("plane.bgtasks.workflow_rule_task.run_state_changed_rules", (str(issue.pk), 42), {}) in queued


@pytest.mark.unit
def test_the_engines_own_change_queues_nothing(project, create_user, queued):
    issue = make_issue(project, "completed")

    _log_state_change(project, issue, create_user, run_rules=False)

    assert not [call for call in queued if "workflow_rule" in call[0]]
