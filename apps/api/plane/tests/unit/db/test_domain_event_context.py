# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Every event says who made the change and from where."""

import pytest
from celery.app.task import Task
from django.db import connection, transaction

from plane.db.models import DomainEvent, Issue, ProjectMember
from plane.events.context import event_context
from plane.tests.unit.utils.workflow_factories import make_issue, make_project, make_rule, relate
from plane.utils.workflow_rules import engine

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def queued(monkeypatch):
    calls = []
    monkeypatch.setattr(Task, "delay", lambda self, *args, **kwargs: calls.append(self.name))
    return calls


@pytest.fixture
def project(db, workspace, create_user):
    project = make_project(workspace, create_user)
    ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=20)
    return project


def last_event(issue):
    return DomainEvent.objects.filter(entity_id=issue.pk).order_by("-id").first()


def setting(name):
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_setting(%s, true)", [f"plane.{name}"])
        return cursor.fetchone()[0] or ""


def rename(issue, value):
    Issue.objects.filter(pk=issue.pk).update(name=value)


@pytest.mark.django_db
def test_request_actor_and_origin(session_client, create_user, project):
    issue = make_issue(project)
    url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{issue.id}/"

    response = session_client.patch(url, {"priority": "high"}, format="json")

    assert response.status_code == 204
    event = last_event(issue)
    assert (event.actor_type, event.actor_id, event.origin) == ("USER", create_user.id, "ui")
    assert event.correlation_id is not None


@pytest.mark.django_db
def test_public_api_origin(api_key_client, create_user, project):
    issue = make_issue(project)
    url = f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}/work-items/{issue.id}/"

    response = api_key_client.patch(url, {"priority": "low"}, format="json")

    assert response.status_code == 200
    event = last_event(issue)
    assert (event.actor_type, event.actor_id, event.origin) == ("USER", create_user.id, "api")


@pytest.mark.django_db
def test_without_context_is_system(project):
    issue = make_issue(project)

    event = last_event(issue)
    assert (event.actor_type, event.actor_id, event.origin) == ("SYSTEM", None, "system")


@pytest.mark.django_db
def test_actor_survives_savepoint_rollback(project):
    issue = make_issue(project)

    with event_context(origin="automation", actor_type="AUTOMATION"):
        with pytest.raises(RuntimeError), transaction.atomic():
            rename(issue, "rolled back")
            raise RuntimeError
        rename(issue, "kept")

    assert last_event(issue).actor_type == "AUTOMATION"


@pytest.mark.django_db
def test_context_nests_and_does_not_leak(project):
    issue = make_issue(project)

    with event_context(origin="ui", chain_depth=0):
        with event_context(origin="automation", actor_type="AUTOMATION", chain_depth=1):
            rename(issue, "inner")
        assert last_event(issue).origin == "automation"
        rename(issue, "outer")
        outer = last_event(issue)

    assert (outer.origin, outer.actor_type, outer.chain_depth) == ("ui", "SYSTEM", 0)
    assert setting("origin") == ""
    rename(issue, "after")
    assert last_event(issue).origin == "system"


@pytest.mark.django_db
def test_reads_set_nothing(project):
    with event_context(origin="ui"):
        list(Issue.objects.all())
        assert setting("origin") == ""


@pytest.mark.django_db
def test_workflow_action_is_automation(project):
    done, open_ = make_issue(project, "completed"), make_issue(project, "started")
    relate(done, open_)
    rule = make_rule(
        "work_item.state_changed", {"state_group": "completed"}, [{"type": "complete_duplicate", "config": {}}]
    )

    engine.run_rule(rule, done, "once")

    event = last_event(open_)
    assert (event.actor_type, event.origin, event.chain_depth) == ("AUTOMATION", "automation", 1)


@pytest.mark.django_db
def test_task_writes_are_labelled(project):
    from plane.celery import enter_task_event_context, exit_task_event_context

    issue = make_issue(project)

    enter_task_event_context(task_id="t1")
    try:
        rename(issue, "from a task")
    finally:
        exit_task_event_context(task_id="t1")

    assert last_event(issue).origin == "task"
    assert setting("origin") == ""
