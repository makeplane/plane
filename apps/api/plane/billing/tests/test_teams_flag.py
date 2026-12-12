# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Teams (roles and teams) is gated by its flag, and the off case is covered.

Tests run with --nomigrations, so the flag row does not exist unless a test
creates it. Each test creates the rows it needs.
"""

import pytest

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag, WorkspaceFeatureFlag
from plane.billing.services import entitlements
from plane.billing.services.entitlements import TEAMS_FLAG_CODE, teams_rejection
from plane.billing.signals import DEFAULT_ON_FOR_NEW_PLANS
from plane.db.models import User, Workspace


@pytest.fixture
def workspace(db):
    owner = User.objects.create(email="teams-owner@plane.so", username="teams-owner")
    return Workspace.objects.create(name="Teams Workspace", owner=owner, slug="teams-workspace")


@pytest.fixture
def teams_flag(db):
    return FeatureFlag.objects.create(
        code=TEAMS_FLAG_CODE,
        name="Teams",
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
class TestTeamsFlag:
    def test_teams_is_granted_to_every_new_plan(self, teams_flag):
        assert TEAMS_FLAG_CODE in DEFAULT_ON_FOR_NEW_PLANS
        plan = Plan.objects.create(code="team", name="Team")

        grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag=teams_flag)
        assert grant.is_enabled is True

    def test_off_case_missing_flag_row_does_not_gate(self, workspace):
        assert FeatureFlag.objects.filter(code=TEAMS_FLAG_CODE).exists() is False

        assert teams_rejection(workspace) is None

    def test_off_case_inactive_flag_does_not_gate(self, workspace, teams_flag):
        teams_flag.is_active = False
        teams_flag.save()

        assert teams_rejection(workspace) is None

    def test_active_flag_refuses_when_the_plan_does_not_grant_it(self, workspace, teams_flag, plan, plan_resolves_to):
        plan_resolves_to(plan)
        PlanFeatureFlag.objects.filter(plan=plan, feature_flag=teams_flag).delete()

        rejection = teams_rejection(workspace)

        assert rejection is not None
        assert rejection["code"] == entitlements.FEATURE_NOT_IN_PLAN_CODE

    def test_active_flag_refuses_when_the_workspace_has_switched_it_off(
        self, workspace, teams_flag, plan, plan_resolves_to
    ):
        plan_resolves_to(plan)
        PlanFeatureFlag.objects.update_or_create(plan=plan, feature_flag=teams_flag, defaults={"is_enabled": True})
        WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=teams_flag, is_enabled=False)

        assert teams_rejection(workspace) is not None

    def test_active_flag_allows_when_granted_and_switched_on(self, workspace, teams_flag, plan, plan_resolves_to):
        plan_resolves_to(plan)
        PlanFeatureFlag.objects.update_or_create(plan=plan, feature_flag=teams_flag, defaults={"is_enabled": True})
        WorkspaceFeatureFlag.objects.create(workspace=workspace, feature_flag=teams_flag, is_enabled=True)

        assert teams_rejection(workspace) is None
