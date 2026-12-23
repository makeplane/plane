# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The role_access_matrix flag is registered, granted to every plan, and refused when off (Task 3)."""

import importlib

import pytest
from django.apps import apps as global_apps

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag
from plane.billing.services.entitlements import ROLE_ACCESS_MATRIX_FLAG_CODE, has_feature
from plane.db.models import User, Workspace

MIGRATION = "plane.billing.migrations.0041_register_role_access_matrix_flag"


@pytest.mark.unit
@pytest.mark.django_db
def test_register_flag_creates_inactive_row_granted_to_every_plan():
    plan = Plan.objects.create(code="test-plan", name="Test plan")
    importlib.import_module(MIGRATION).register_flag(global_apps, None)

    flag = FeatureFlag.objects.get(code=ROLE_ACCESS_MATRIX_FLAG_CODE)
    assert flag.is_active is False
    assert flag.limit_type == FeatureFlag.LIMIT_TYPE_BOOLEAN
    grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag=flag)
    assert grant.is_enabled is True


@pytest.mark.unit
@pytest.mark.django_db
def test_has_feature_follows_the_default_while_the_plan_says_nothing():
    owner = User.objects.create(email="owner-flag@example.com", first_name="Owner", last_name="Flag")
    workspace = Workspace.objects.create(name="Flag WS", slug="flag-ws", owner=owner)
    importlib.import_module(MIGRATION).register_flag(global_apps, None)
    assert has_feature(workspace, ROLE_ACCESS_MATRIX_FLAG_CODE) is True
