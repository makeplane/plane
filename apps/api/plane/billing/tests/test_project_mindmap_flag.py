# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Project mindmap: the flag, its plan gate and its catalogue registration."""

# Python imports
from importlib import import_module

# Third party imports
import pytest

# Django imports
from django.apps import apps

# Module imports
from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag
from plane.billing.services.entitlements import (
    FEATURE_NOT_IN_PLAN_CODE,
    PROJECT_MINDMAP_FLAG_CODE,
    project_mindmap_rejection,
)


def _flag(is_active):
    FeatureFlag.objects.update_or_create(
        code=PROJECT_MINDMAP_FLAG_CODE, defaults={"name": "mindmap", "is_active": is_active}
    )


@pytest.mark.django_db
def test_allowed_when_flag_row_missing(workspace_factory):
    workspace = workspace_factory(name="mindmap-missing")

    assert not FeatureFlag.objects.filter(code=PROJECT_MINDMAP_FLAG_CODE).exists()
    assert project_mindmap_rejection(workspace) is None


@pytest.mark.django_db
def test_refused_when_active_and_plan_lacks_it(workspace_factory):
    workspace = workspace_factory(name="mindmap-refused")
    _flag(True)

    rejection = project_mindmap_rejection(workspace)

    assert rejection is not None
    assert rejection["code"] == FEATURE_NOT_IN_PLAN_CODE


@pytest.mark.django_db
def test_allowed_when_active_and_plan_has_it(workspace_factory, monkeypatch):
    from plane.billing.services import entitlements

    workspace = workspace_factory(name="mindmap-allowed")
    _flag(True)
    monkeypatch.setattr(entitlements, "has_feature", lambda workspace, code: code == PROJECT_MINDMAP_FLAG_CODE)

    assert project_mindmap_rejection(workspace) is None


@pytest.mark.django_db
def test_flag_migration_grants_every_plan_and_ships_inactive():
    plan = Plan.objects.create(code="mindmap-any", name="mindmap-any")
    migration = import_module("plane.billing.migrations.0038_register_project_mindmap_flag")

    migration.register_flag(apps, None)

    flag = FeatureFlag.objects.get(code=PROJECT_MINDMAP_FLAG_CODE)
    assert flag.is_active is False
    assert flag.limit_type == "boolean"
    assert flag.category == "project"
    assert PlanFeatureFlag.objects.get(plan=plan, feature_flag=flag).is_enabled is True
