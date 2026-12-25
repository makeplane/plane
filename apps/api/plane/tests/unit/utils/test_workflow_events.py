# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The workflow engine fed from domain events instead of the activity task."""

import uuid
from datetime import timedelta

import pytest
from celery.app.task import Task
from django.utils import timezone

from plane.bgtasks.issue_activities_task import issue_activity
from plane.bgtasks.workflow_rule_task import run_rules_for_event
from plane.db.models import DomainEvent, Issue, ProjectMember, State, WorkflowRun
from plane.utils.state_rollup import propagate_from_issue

from .workflow_factories import make_issue, make_project, make_rule, relate, state_of

pytestmark = pytest.mark.unit

COMPLETE_DUPLICATE = {"type": "complete_duplicate", "config": {}}


@pytest.fixture(autouse=True)
def queued(monkeypatch):
    calls = []
    monkeypatch.setattr(Task, "delay", lambda self, *args, **kwargs: calls.append(self.name))
    return calls


@pytest.fixture
def hub(settings):
    settings.WORKFLOW_EVENT_SOURCE = "hub"


@pytest.fixture
def project(db, workspace, create_user):
    project = make_project(workspace, create_user)
    ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=20)
    return project


@pytest.fixture
def rule(db):
    return make_rule("work_item.state_changed", {"state_group": "completed"}, [COMPLETE_DUPLICATE])


def finish(project):
    """A duplicate pair whose first work item has just been completed, and the event of that change."""
    first, second = make_issue(project, "started"), make_issue(project, "started")
    relate(first, second)
    Issue.objects.filter(pk=first.pk).update(state=state_of(project, "completed"))
    event = DomainEvent.objects.filter(entity_id=first.pk, type="work_item.updated").order_by("-id").first()
    return first, second, event


def group(issue):
    return Issue.objects.get(pk=issue.pk).state.group


def test_direct_mode_ignores_events(project, rule):
    _, second, event = finish(project)

    assert run_rules_for_event(str(event.event_id)) == 0
    assert group(second) == "started"


def test_hub_mode_runs_rule_from_event(hub, project, rule):
    # a queryset update, as the auto-close task does, reaches the rule too
    first, second, event = finish(project)

    assert run_rules_for_event(str(event.event_id)) == 1
    assert group(second) == "completed"
    run = WorkflowRun.objects.get(rule=rule, issue=first)
    assert run.dedupe_key == f"{Issue.objects.get(pk=first.pk).state_id}:{event.id}"


def test_same_event_twice_runs_once(hub, project, rule):
    _, _, event = finish(project)

    run_rules_for_event(str(event.event_id))

    assert run_rules_for_event(str(event.event_id)) == 0
    assert WorkflowRun.objects.filter(rule=rule).count() == 1


def test_the_engines_own_change_runs_nothing(hub, project, rule):
    _, second, event = finish(project)
    run_rules_for_event(str(event.event_id))
    own = DomainEvent.objects.filter(entity_id=second.pk, type="work_item.updated").order_by("-id").first()

    assert own.origin == "automation"
    assert run_rules_for_event(str(own.event_id)) == 0


def test_missing_or_deleted_issue_is_ignored(hub, project, rule):
    first, _, event = finish(project)
    Issue.objects.filter(pk=first.pk).update(deleted_at=timezone.now())

    assert run_rules_for_event(str(event.event_id)) == 0
    assert run_rules_for_event(str(uuid.uuid4())) == 0


def test_stale_event_is_ignored(hub, project, rule):
    _, _, event = finish(project)
    DomainEvent.objects.filter(pk=event.pk).update(occurred_at=timezone.now() - timedelta(hours=25))

    assert run_rules_for_event(str(event.event_id)) == 0


def test_hub_mode_activity_does_not_queue_rules(hub, project, create_user, queued):
    issue = make_issue(project, "completed")

    issue_activity(
        type="issue.activity.updated",
        requested_data=f'{{"state": "{issue.state_id}"}}',
        current_instance=f'{{"state": "{state_of(project, "started").pk}"}}',
        issue_id=str(issue.pk),
        actor_id=str(create_user.pk),
        project_id=str(project.pk),
        epoch=42,
    )

    assert not [name for name in queued if "workflow_rule" in name]


def test_rollup_change_is_not_marked_automation(hub, project, monkeypatch):
    monkeypatch.setattr("plane.utils.state_rollup.state_rollup_enabled", lambda workspace: True)
    parent = make_issue(project, "started")
    child = make_issue(project, "completed", parent=parent)

    propagate_from_issue(child.pk)

    assert group(parent) == "completed"
    event = DomainEvent.objects.filter(entity_id=parent.pk, type="work_item.updated").order_by("-id").first()
    assert event.origin == "rollup"
    assert State.objects.get(pk=event.current["state_id"]).group == "completed"
