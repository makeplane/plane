# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Gate of automatic state roll-up (parent work items and modules)."""

# Python imports
import importlib

# Third party imports
import pytest
from django.apps import apps as django_apps

# Module imports
from plane.billing.models import (
    BillingCycle,
    FeatureFlag,
    Plan,
    PlanFeatureFlag,
    Subscription,
    SubscriptionStatus,
    WorkspaceFeatureFlag,
)
from plane.billing.services.entitlements import STATE_ROLLUP_FLAG_CODE, state_rollup_enabled


def _granted_workspace(workspace_factory, plan_enabled=True):
    workspace = workspace_factory(name="rollup")
    plan = Plan.objects.create(code="rollup-plan", name="Rollup")
    Subscription.objects.create(
        user=workspace.owner,
        workspace=workspace,
        plan=plan,
        status=SubscriptionStatus.ACTIVE,
        seats=1,
        cycle=BillingCycle.MONTHLY,
    )
    flag = FeatureFlag.objects.create(
        code=STATE_ROLLUP_FLAG_CODE, name="rollup", limit_type="boolean", is_active=True
    )
    PlanFeatureFlag.objects.create(plan=plan, feature_flag=flag, is_enabled=plan_enabled)
    WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=flag, is_enabled=True)
    return workspace


@pytest.mark.django_db
def test_state_rollup_is_on_for_every_plan_by_default(workspace_factory):
    workspace = _granted_workspace(workspace_factory)
    assert state_rollup_enabled(workspace) is True


@pytest.mark.django_db
def test_state_rollup_is_off_when_flag_is_disabled_for_the_plan(workspace_factory):
    workspace = _granted_workspace(workspace_factory, plan_enabled=False)
    assert state_rollup_enabled(workspace) is False


@pytest.mark.django_db
def test_state_rollup_is_allowed_while_catalogue_row_is_inactive(workspace_factory):
    workspace = _granted_workspace(workspace_factory, plan_enabled=False)
    FeatureFlag.objects.filter(code=STATE_ROLLUP_FLAG_CODE).update(is_active=False)
    assert state_rollup_enabled(workspace) is True


@pytest.mark.django_db
def test_migration_registers_inactive_boolean_flag_granted_to_every_plan():
    plan = Plan.objects.create(code="any-plan", name="Any")
    migration = importlib.import_module("plane.billing.migrations.0042_register_state_rollup_flag")

    migration.register_flag(django_apps, None)

    flag = FeatureFlag.objects.get(code=STATE_ROLLUP_FLAG_CODE)
    assert flag.limit_type == "boolean"
    assert flag.is_active is False
    assert PlanFeatureFlag.objects.get(plan=plan, feature_flag=flag).is_enabled is True
