# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag, WorkspaceFeatureFlag
from plane.db.models import WorkflowSetting, WorkspaceMember
from plane.utils.workflow_settings import effective_setting


@pytest.fixture
def workflow_flag(db):
    """The workflow settings flag, active. The plan is created first so the default grant signal adds nothing."""
    Plan.objects.create(code="free", name="Free", is_active=True)
    return FeatureFlag.objects.create(
        code="workflow_settings", name="Workflow settings", limit_type="boolean", is_active=True
    )


def _url(workspace):
    return f"/api/workspaces/{workspace.slug}/workflow-settings/"


@pytest.mark.contract
@pytest.mark.django_db
def test_the_plan_that_does_not_grant_the_flag_refuses_read_and_write(session_client, workspace, workflow_flag):
    get = session_client.get(_url(workspace))
    patch = session_client.patch(_url(workspace), {"key": "auto_close", "value": 3}, format="json")

    assert get.status_code == status.HTTP_403_FORBIDDEN
    assert patch.status_code == status.HTTP_403_FORBIDDEN
    assert not WorkflowSetting.objects.filter(workspace=workspace, key="auto_close").exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_a_granted_workspace_lists_every_automation_with_its_source(session_client, workspace, workflow_flag):
    PlanFeatureFlag.objects.create(plan=Plan.objects.get(code="free"), feature_flag=workflow_flag, is_enabled=True)
    WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=workflow_flag, is_enabled=True)

    response = session_client.get(_url(workspace))

    assert response.status_code == status.HTTP_200_OK
    keys = [item["key"] for item in response.data]
    assert keys == ["state_rollup", "auto_close", "blocked_gate"]
    blocked = next(item for item in response.data if item["key"] == "blocked_gate")
    assert blocked["configurable"] is False
    assert blocked["source"] == "default"


@pytest.mark.contract
@pytest.mark.django_db
def test_patch_writes_the_override_and_reports_its_source(session_client, workspace, workflow_flag):
    PlanFeatureFlag.objects.create(plan=Plan.objects.get(code="free"), feature_flag=workflow_flag, is_enabled=True)
    WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=workflow_flag, is_enabled=True)

    response = session_client.patch(_url(workspace), {"key": "auto_close", "value": 6}, format="json")

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {"key": "auto_close", "configurable": True, "value": 6, "source": "workspace"}
    assert effective_setting(workspace, "auto_close") == 6


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    "body",
    [
        {"key": "auto_close", "value": 13},
        {"key": "auto_close", "value": -1},
        {"key": "auto_close", "value": "abc"},
        {"key": "blocked_gate", "value": False},
        {"key": "not_a_key", "value": 1},
    ],
)
def test_invalid_patches_are_refused_and_write_nothing(session_client, workspace, workflow_flag, body):
    PlanFeatureFlag.objects.create(plan=Plan.objects.get(code="free"), feature_flag=workflow_flag, is_enabled=True)
    WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=workflow_flag, is_enabled=True)

    response = session_client.patch(_url(workspace), body, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not WorkflowSetting.objects.filter(workspace=workspace).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_a_workspace_member_can_read_but_not_write(
    session_client, workspace, workflow_flag, create_user, create_bot_user
):
    from plane.app.permissions import ROLE

    PlanFeatureFlag.objects.create(plan=Plan.objects.get(code="free"), feature_flag=workflow_flag, is_enabled=True)
    WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=workflow_flag, is_enabled=True)
    WorkspaceMember.objects.filter(workspace=workspace, member=create_user).update(role=ROLE.MEMBER.value)

    read = session_client.get(_url(workspace))
    write = session_client.patch(_url(workspace), {"key": "auto_close", "value": 3}, format="json")

    assert read.status_code == status.HTTP_200_OK
    assert write.status_code == status.HTTP_403_FORBIDDEN
