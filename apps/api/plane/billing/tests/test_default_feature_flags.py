# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The default feature flags apply to every workspace, and the workspace's plan wins over them."""

import pytest

from plane.billing.models import (
    FeatureFlag,
    Plan,
    PlanFeatureFlag,
    Subscription,
    SubscriptionStatus,
    WorkspaceFeatureFlag,
)
from plane.billing.services.entitlements import (
    feature_gate_rejection,
    feature_limit_rejection,
    get_feature_flag_rows,
    has_feature,
)
from plane.db.models import User, WorkspaceMember


def make_flag(code="sys_flag", on_by_default=True, **fields):
    # ``is_active`` False is what "on for everyone by default" is stored as
    return FeatureFlag.objects.create(code=code, name=code, is_active=not on_by_default, **fields)


def buy_plan(workspace, flag=None, **grant):
    """Subscribe the workspace to a plan; ``grant`` is what the plan says about ``flag``."""
    plan = Plan.objects.create(code=f"plan-{workspace.slug}", name="Plan", is_active=True)
    Subscription.objects.create(user=workspace.owner, workspace=workspace, plan=plan, status=SubscriptionStatus.ACTIVE)
    if flag is not None:
        PlanFeatureFlag.objects.create(plan=plan, feature_flag=flag, **grant)
    return plan


def row_of(workspace, code):
    return next(row for row in get_feature_flag_rows(workspace) if row["code"] == code)


@pytest.mark.unit
class TestDefaultFeatureFlags:
    def test_default_on_reaches_a_workspace_without_a_plan(self, workspace_factory):
        workspace = workspace_factory(name="bare")
        make_flag()

        assert has_feature(workspace, "sys_flag")
        assert feature_gate_rejection(workspace, "sys_flag") is None
        assert row_of(workspace, "sys_flag")["has_access"]

    def test_default_on_reaches_a_plan_that_says_nothing(self, workspace_factory):
        workspace = workspace_factory(name="silent")
        make_flag()
        buy_plan(workspace)

        assert has_feature(workspace, "sys_flag")

    def test_plan_off_beats_default_on(self, workspace_factory):
        workspace = workspace_factory(name="planoff")
        buy_plan(workspace, make_flag(), is_enabled=False)

        assert not has_feature(workspace, "sys_flag")
        assert feature_gate_rejection(workspace, "sys_flag")["code"] == "feature_not_in_plan"
        row = row_of(workspace, "sys_flag")
        assert not row["has_access"] and not row["is_enabled"]

    def test_plan_on_beats_default_off_without_any_switch(self, workspace_factory):
        workspace = workspace_factory(name="planon")
        buy_plan(workspace, make_flag(on_by_default=False), is_enabled=True)

        assert has_feature(workspace, "sys_flag")
        assert row_of(workspace, "sys_flag")["is_enabled"]

    def test_default_off_and_a_silent_plan_is_off(self, workspace_factory):
        workspace = workspace_factory(name="off")
        make_flag(on_by_default=False)
        buy_plan(workspace)

        assert not has_feature(workspace, "sys_flag")
        assert feature_gate_rejection(workspace, "sys_flag") is not None

    def test_the_workspace_can_still_switch_a_feature_off(self, workspace_factory):
        workspace = workspace_factory(name="switched")
        flag = make_flag()
        WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=flag, is_enabled=False)

        assert not has_feature(workspace, "sys_flag")
        row = row_of(workspace, "sys_flag")
        assert row["has_access"] and not row["is_enabled"]

    def test_the_plan_number_limits_a_default_on_feature(self, workspace_factory):
        workspace = workspace_factory(name="limited")
        flag = make_flag(limit_type=FeatureFlag.LIMIT_TYPE_NUMBER)
        buy_plan(workspace, flag, is_enabled=True, limit_value=2)

        assert feature_limit_rejection(workspace, "sys_flag", used=1) is None
        assert feature_limit_rejection(workspace, "sys_flag", used=2)["code"] == "feature_limit_reached"

    def test_a_default_on_number_feature_without_a_plan_number_is_unbounded(self, workspace_factory):
        bare = workspace_factory(name="nolimit")
        silent = workspace_factory(name="nonumber")
        flag = make_flag(limit_type=FeatureFlag.LIMIT_TYPE_NUMBER)
        buy_plan(silent, flag, is_enabled=True)

        assert feature_limit_rejection(bare, "sys_flag", used=999) is None
        assert feature_limit_rejection(silent, "sys_flag", used=999) is None


def test_a_workspace_admin_can_switch_off_a_default_feature(client, workspace_factory):
    workspace = workspace_factory(name="admin")
    WorkspaceMember.objects.create(workspace=workspace, member=workspace.owner, role=20)
    make_flag()
    client.force_authenticate(user=workspace.owner)

    response = client.post(f"/api/billing/workspaces/{workspace.slug}/feature-flags/sys_flag/disable/")

    assert response.status_code == 200, response.content
    assert not has_feature(workspace, "sys_flag")

    response = client.post(f"/api/billing/workspaces/{workspace.slug}/feature-flags/sys_flag/enable/")

    assert response.status_code == 200, response.content
    assert has_feature(workspace, "sys_flag")


def test_a_plan_can_switch_a_number_feature_off_without_naming_a_number(db):
    from plane.billing.api.serializers import PlanFeatureFlagSerializer

    flag = make_flag(limit_type=FeatureFlag.LIMIT_TYPE_NUMBER)
    plan = Plan.objects.create(code="serial", name="Serial", is_active=True)

    off = PlanFeatureFlagSerializer(data={"feature_flag": str(flag.pk), "is_enabled": False, "plan": str(plan.pk)})

    assert off.is_valid(), off.errors


def test_a_plan_may_leave_the_number_of_a_default_on_feature_empty(db):
    from plane.billing.api.serializers import PlanFeatureFlagSerializer

    flag = make_flag(limit_type=FeatureFlag.LIMIT_TYPE_NUMBER)
    plan = Plan.objects.create(code="empty-number", name="Empty", is_active=True)

    blank = PlanFeatureFlagSerializer(data={"feature_flag": str(flag.pk), "limit_value": None, "plan": str(plan.pk)})

    assert blank.is_valid(), blank.errors


@pytest.mark.parametrize("is_project_manager", [False, True])
def test_only_a_workspace_admin_can_switch_a_feature(client, workspace_factory, is_project_manager):
    workspace = workspace_factory(name="members")
    member = User.objects.create(username="member", email="member@example.com")
    WorkspaceMember.objects.create(
        workspace=workspace, member=member, role=15, default_project_manager=is_project_manager
    )
    make_flag()
    client.force_authenticate(user=member)
    url = f"/api/billing/workspaces/{workspace.slug}/feature-flags/sys_flag"

    assert client.post(f"{url}/disable/").status_code == 403
    assert client.post(f"{url}/enable/").status_code == 403
    assert not WorkspaceFeatureFlag.objects.filter(workspace=workspace).exists()
