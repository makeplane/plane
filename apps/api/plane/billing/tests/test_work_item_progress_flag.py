# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The work item progress rating is gated by its flag, and the off case is covered.

Tests run with --nomigrations, so the flag row does not exist unless a test
creates it. Each test creates the rows it needs.
"""

import pytest

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag, WorkspaceFeatureFlag
from plane.billing.services import entitlements
from plane.billing.services.entitlements import WORK_ITEM_PROGRESS_FLAG_CODE, work_item_progress_rejection
from plane.billing.signals import DEFAULT_ON_FOR_NEW_PLANS
from plane.db.models import User, Workspace


@pytest.fixture
def workspace(db):
    # plane/tests/conftest.py provides a richer workspace fixture, but it is not visible from billing tests.
    owner = User.objects.create(email="billing-owner@plane.so", username="billing-owner")
    return Workspace.objects.create(name="Billing Workspace", owner=owner, slug="billing-workspace")


@pytest.fixture
def progress_flag(db):
    return FeatureFlag.objects.create(
        code=WORK_ITEM_PROGRESS_FLAG_CODE,
        name="Work item progress",
        limit_type="boolean",
        is_active=True,
    )


@pytest.fixture
def plan(db):
    return Plan.objects.create(code="team", name="Team")


@pytest.fixture
def plan_resolves_to(monkeypatch):
    """Make the workspace resolve to the given plan, so the test controls the plan layer."""

    def _set(plan):
        monkeypatch.setattr(entitlements, "resolve_workspace_plan", lambda workspace: plan)

    return _set


@pytest.mark.unit
@pytest.mark.django_db
class TestWorkItemProgressFlag:
    def test_new_plan_is_granted_the_flag_enabled(self, progress_flag):
        plan = Plan.objects.create(code="team", name="Team")

        grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag=progress_flag)
        assert grant.is_enabled is True
        assert WORK_ITEM_PROGRESS_FLAG_CODE in DEFAULT_ON_FOR_NEW_PLANS

    def test_off_case_missing_flag_row_does_not_gate(self, workspace):
        assert FeatureFlag.objects.filter(code=WORK_ITEM_PROGRESS_FLAG_CODE).exists() is False

        assert work_item_progress_rejection(workspace) is None

    def test_off_case_inactive_flag_does_not_gate(self, workspace, progress_flag):
        progress_flag.is_active = False
        progress_flag.save()

        assert work_item_progress_rejection(workspace) is None

    def test_active_flag_refuses_when_the_plan_does_not_grant_it(
        self, workspace, progress_flag, plan, plan_resolves_to
    ):
        # A new plan is granted the flag by the signal, so remove that grant to test the plan layer.
        PlanFeatureFlag.objects.filter(plan=plan, feature_flag=progress_flag).delete()
        plan_resolves_to(plan)
        WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=progress_flag, is_enabled=True)

        rejection = work_item_progress_rejection(workspace)

        assert rejection is not None
        assert rejection["code"]

    def test_active_flag_refuses_when_the_workspace_has_switched_it_off(
        self, workspace, progress_flag, plan, plan_resolves_to
    ):
        plan_resolves_to(plan)
        PlanFeatureFlag.objects.update_or_create(plan=plan, feature_flag=progress_flag, defaults={"is_enabled": True})
        WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=progress_flag, is_enabled=False)

        assert work_item_progress_rejection(workspace) is not None

    def test_active_flag_allows_when_granted_and_switched_on(self, workspace, progress_flag, plan, plan_resolves_to):
        plan_resolves_to(plan)
        PlanFeatureFlag.objects.update_or_create(plan=plan, feature_flag=progress_flag, defaults={"is_enabled": True})
        WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=progress_flag, is_enabled=True)

        assert work_item_progress_rejection(workspace) is None
