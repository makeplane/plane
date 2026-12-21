# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

import pytest

from plane.db.models import User, WorkflowSetting
from plane.utils.workflow_settings import effective_setting

from .conftest import force_instance_admin_login

URL = "/api/billing/admin/workflow-settings/"


@pytest.mark.django_db
def test_the_instance_admin_sees_each_automation_with_its_default(client, instance_admin):
    force_instance_admin_login(client, instance_admin)

    response = client.get(URL)

    assert response.status_code == 200
    body = response.json()
    assert [item["key"] for item in body] == ["state_rollup", "auto_close", "blocked_gate"]
    auto_close = next(item for item in body if item["key"] == "auto_close")
    assert auto_close == {"key": "auto_close", "configurable": True, "value": 0, "source": "default"}


@pytest.mark.django_db
def test_patching_the_default_changes_what_a_workspace_without_an_override_gets(client, instance_admin):
    from plane.db.models import Workspace

    workspace = Workspace.objects.create(name="Acme", slug="wf-acme", owner=instance_admin)
    force_instance_admin_login(client, instance_admin)

    response = client.patch(URL, {"key": "auto_close", "value": 3}, content_type="application/json")

    assert response.status_code == 200
    assert response.json() == {"key": "auto_close", "configurable": True, "value": 3, "source": "instance"}
    assert effective_setting(workspace, "auto_close") == 3


@pytest.mark.django_db
@pytest.mark.parametrize(
    "body",
    [
        {"key": "auto_close", "value": 13},
        {"key": "blocked_gate", "value": False},
        {"key": "not_a_key", "value": 1},
    ],
)
def test_invalid_defaults_are_refused_and_write_nothing(client, instance_admin, body):
    force_instance_admin_login(client, instance_admin)

    response = client.patch(URL, body, content_type="application/json")

    assert response.status_code == 400
    assert not WorkflowSetting.objects.filter(workspace__isnull=True).exists()


@pytest.mark.django_db
def test_a_plain_user_cannot_read_or_change_the_defaults(client):
    plain = User.objects.create(username="wf-plain", email="wf-plain@example.com")
    client.force_login(plain)

    assert client.get(URL).status_code in (401, 403)
    assert client.patch(URL, {"key": "auto_close", "value": 3}, content_type="application/json").status_code in (
        401,
        403,
    )
