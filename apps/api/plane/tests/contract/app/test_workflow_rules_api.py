# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The instance admin writes the rules; a workspace admin may only switch one off for their workspace."""

from datetime import datetime, timezone as dt_timezone

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.billing.tests.conftest import force_instance_admin_login, instance, instance_admin  # noqa: F401
from plane.db.models import User, WorkflowRule, WorkflowRuleOptOut, WorkflowRun
from plane.tests.unit.utils.workflow_factories import make_issue, make_project, make_rule, make_user, notify

URL = "/api/instances/workflow-rules/"
LONG_AGO = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)


@pytest.fixture(autouse=True)
def quiet_tasks(monkeypatch):
    from celery.app.task import Task

    monkeypatch.setattr(Task, "delay", lambda self, *args, **kwargs: None)


@pytest.fixture
def god(db, instance_admin):  # noqa: F811
    # the shared fixtures leave usernames empty, and only one user may have the empty one
    User.objects.filter(pk=instance_admin.pk).update(username="instance-admin")
    client = APIClient()
    force_instance_admin_login(client, instance_admin)
    return client


def _payload(**overrides):
    payload = {
        "name": "Late",
        "trigger": "work_item.overdue",
        "trigger_config": {"from_hours": 24, "to_hours": 72},
        "conditions": [],
        "actions": [notify("assignees")],
    }
    payload.update(overrides)
    return payload


def _late_rule(**fields):
    return make_rule("work_item.overdue", {"from_hours": 24, "to_hours": 72}, [notify("assignees")], **fields)


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["", "runs/"])
def test_only_instance_admins_reach_the_rules(create_user, path):
    for client in (APIClient(), _client(create_user)):
        response = client.get(URL + path)

        assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)


@pytest.mark.django_db
def test_list_and_create(god):
    created = god.post(URL, _payload(), format="json")

    assert created.status_code == status.HTTP_201_CREATED, created.data
    assert (created.data["is_enabled"], created.data["enabled_at"], created.data["code"]) == (False, None, None)
    listed = god.get(URL)
    assert [rule["id"] for rule in listed.data["rules"]] == [created.data["id"]]


@pytest.mark.django_db
def test_a_rule_that_makes_no_sense_is_refused(god):
    response = god.post(URL, _payload(actions=[{"type": "complete_duplicate", "config": {}}]), format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["error"]
    assert not WorkflowRule.objects.exists()


@pytest.mark.django_db
def test_switching_on_and_retiming_restart_the_clock(god):
    rule = _late_rule(is_enabled=False, enabled_at=None)

    god.patch(f"{URL}{rule.pk}/", {"is_enabled": True}, format="json")
    rule.refresh_from_db()
    assert rule.enabled_at is not None

    WorkflowRule.objects.filter(pk=rule.pk).update(enabled_at=LONG_AGO)
    god.patch(f"{URL}{rule.pk}/", {"name": "Renamed"}, format="json")
    rule.refresh_from_db()
    assert (rule.name, rule.enabled_at) == ("Renamed", LONG_AGO)

    god.patch(f"{URL}{rule.pk}/", {"trigger_config": {"from_hours": 48, "to_hours": 72}}, format="json")
    rule.refresh_from_db()
    assert rule.enabled_at > LONG_AGO


@pytest.mark.django_db
def test_is_enabled_must_be_a_boolean(god):
    rule = _late_rule(is_enabled=False)

    response = god.patch(f"{URL}{rule.pk}/", {"is_enabled": "no"}, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_a_ready_rule_cannot_be_deleted(god):
    builtin, own = _late_rule(code="overdue_24_72"), _late_rule()

    assert god.delete(f"{URL}{builtin.pk}/").status_code == status.HTTP_400_BAD_REQUEST
    assert god.delete(f"{URL}{own.pk}/").status_code == status.HTTP_204_NO_CONTENT
    assert list(WorkflowRule.objects.values_list("pk", flat=True)) == [builtin.pk]


@pytest.mark.django_db
def test_the_run_history_names_what_was_touched(god, workspace, create_user):
    rule = _late_rule(name="Late")
    project = make_project(workspace, create_user)
    issue = make_issue(project)
    WorkflowRun.objects.create(
        rule=rule, workspace=workspace, project=project, issue=issue, dedupe_key="k", status="success", detail="ok"
    )

    [run] = god.get(f"{URL}runs/?rule={rule.pk}").data["runs"]

    assert (run["rule_name"], run["workspace_slug"], run["status"], run["detail"]) == (
        "Late",
        workspace.slug,
        "success",
        "ok",
    )
    assert run["issue_identifier"] == f"{project.identifier}-{issue.sequence_id}"
    assert run["issue_name"] == issue.name
    assert god.get(f"{URL}runs/?rule=nonsense").status_code == status.HTTP_400_BAD_REQUEST


def _workspace_url(workspace, rule=None):
    base = f"/api/workspaces/{workspace.slug}/workflow-rules/"
    return f"{base}{rule.pk}/" if rule else base


@pytest.mark.django_db
def test_a_workspace_sees_the_rules_that_are_on(workspace):
    on, _ = _late_rule(name="On"), _late_rule(name="Off", is_enabled=False)

    response = _client(make_user(workspace)).get(_workspace_url(workspace))

    assert response.status_code == status.HTTP_200_OK
    assert response.data == [{"id": str(on.pk), "name": "On", "is_on": True}]


@pytest.mark.django_db
def test_only_a_workspace_admin_switches_a_rule_off(workspace, create_user):
    rule = _late_rule()

    refused = _client(make_user(workspace)).patch(_workspace_url(workspace, rule), {"is_on": False}, format="json")
    assert refused.status_code == status.HTTP_403_FORBIDDEN

    admin = _client(create_user)
    off = admin.patch(_workspace_url(workspace, rule), {"is_on": False}, format="json")
    assert (off.status_code, off.data["is_on"]) == (status.HTTP_200_OK, False)
    assert WorkflowRuleOptOut.objects.filter(rule=rule, workspace=workspace).count() == 1

    on = admin.patch(_workspace_url(workspace, rule), {"is_on": True}, format="json")
    assert on.data["is_on"] is True
    assert not WorkflowRuleOptOut.objects.filter(rule=rule, workspace=workspace).exists()


@pytest.mark.django_db
def test_switching_off_needs_a_rule_that_is_on_and_a_boolean(workspace, create_user):
    admin = _client(create_user)

    hidden = _late_rule(is_enabled=False)
    assert admin.patch(_workspace_url(workspace, hidden), {"is_on": False}, format="json").status_code == 404
    assert admin.patch(_workspace_url(workspace, _late_rule()), {"is_on": "no"}, format="json").status_code == 400


@pytest.mark.django_db
def test_a_workspace_without_the_feature_is_refused(workspace, create_user, monkeypatch):
    monkeypatch.setattr(
        "plane.app.views.workspace.workflow_rules.feature_gate_rejection",
        lambda workspace, code, message=None: {"code": "feature_not_in_plan", "error": "no"},
    )

    response = _client(create_user).get(_workspace_url(workspace))

    assert response.status_code == status.HTTP_403_FORBIDDEN
