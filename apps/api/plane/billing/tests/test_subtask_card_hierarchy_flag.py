# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The hierarchy marks on sub-item cards are gated by their flag, and the off case is covered.

The gate is read by the web app through has_feature(). Tests run with --nomigrations, so each test
creates the rows it needs.
"""

import importlib

import pytest
from django.apps import apps

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag
from plane.billing.services import entitlements
from plane.billing.signals import DEFAULT_ON_FOR_NEW_PLANS
from plane.db.models import User, Workspace

CODE = "subtask_card_hierarchy"
migration = importlib.import_module("plane.billing.migrations.0045_register_subtask_card_hierarchy_flag")


@pytest.fixture
def workspace(db):
    owner = User.objects.create(email="billing-owner@plane.so", username="billing-owner")
    return Workspace.objects.create(name="Billing Workspace", owner=owner, slug="billing-workspace")


@pytest.mark.unit
@pytest.mark.django_db
class TestSubtaskCardHierarchyFlag:
    def test_registering_grants_every_plan(self):
        plan = Plan.objects.create(code="team", name="Team")

        migration.register_flag(apps, None)

        assert PlanFeatureFlag.objects.get(plan=plan, feature_flag__code=CODE).is_enabled is True
        assert CODE in DEFAULT_ON_FOR_NEW_PLANS

    def test_off_case_a_plan_without_the_grant_does_not_get_the_feature(self, workspace, monkeypatch):
        flag = FeatureFlag.objects.create(code=CODE, name="Hierarchy", limit_type="boolean", is_active=True)
        plan = Plan.objects.create(code="team", name="Team")
        PlanFeatureFlag.objects.filter(plan=plan, feature_flag=flag).delete()
        monkeypatch.setattr(entitlements, "resolve_workspace_plan", lambda workspace: plan)

        assert entitlements.has_feature(workspace, CODE) is False
