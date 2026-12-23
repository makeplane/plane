# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A new plan is granted the default-on flags, and nothing else.

Tests run with --nomigrations, so the design_system flag row does not exist
unless a test creates it. Each test creates the rows it needs.
"""

import pytest

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag
from plane.billing.services import entitlements
from plane.billing.signals import DEFAULT_ON_FOR_NEW_PLANS


@pytest.mark.django_db
def test_new_plan_gets_default_flag_enabled_when_flag_is_registered():
    FeatureFlag.objects.create(code="design_system", name="Design System", limit_type="boolean")

    plan = Plan.objects.create(code="team", name="Team")

    grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag__code="design_system")
    assert grant.is_enabled is True


@pytest.mark.django_db
def test_new_plan_is_created_without_grant_when_flag_is_not_registered():
    plan = Plan.objects.create(code="team", name="Team")

    assert not PlanFeatureFlag.objects.filter(plan=plan).exists()


@pytest.mark.django_db
def test_flag_outside_the_default_list_is_not_granted_to_new_plan():
    other = FeatureFlag.objects.create(code="some_other_flag", name="Other", limit_type="boolean")

    plan = Plan.objects.create(code="team", name="Team")

    assert "design_system" in DEFAULT_ON_FOR_NEW_PLANS
    assert not PlanFeatureFlag.objects.filter(plan=plan, feature_flag=other).exists()


@pytest.mark.django_db
def test_new_plan_gets_design_system_template_flag_enabled():
    FeatureFlag.objects.create(code="design_system_template", name="UI Kit template", limit_type="boolean")

    plan = Plan.objects.create(code="team", name="Team")

    grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag__code="design_system_template")
    assert grant.is_enabled is True
    assert "design_system_template" in DEFAULT_ON_FOR_NEW_PLANS


@pytest.mark.django_db
def test_new_plan_gets_analytic_flag_enabled():
    FeatureFlag.objects.create(code="analytic", name="Analytic", limit_type="boolean")

    plan = Plan.objects.create(code="team", name="Team")

    grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag__code="analytic")
    assert grant.is_enabled is True
    assert "analytic" in DEFAULT_ON_FOR_NEW_PLANS


@pytest.mark.django_db
def test_new_plan_gets_home_tabs_flag_enabled():
    FeatureFlag.objects.create(code="home_tabs", name="Home tabs", limit_type="boolean")

    plan = Plan.objects.create(code="team", name="Team")

    grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag__code="home_tabs")
    assert grant.is_enabled is True
    assert "home_tabs" in DEFAULT_ON_FOR_NEW_PLANS


@pytest.mark.django_db
def test_new_plan_gets_project_report_flag_enabled():
    FeatureFlag.objects.create(code="project_report", name="Project report", limit_type="boolean")

    plan = Plan.objects.create(code="team", name="Team")

    grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag__code="project_report")
    assert grant.is_enabled is True
    assert "project_report" in DEFAULT_ON_FOR_NEW_PLANS


@pytest.mark.django_db
def test_saving_an_existing_plan_does_not_add_the_default_grant():
    plan = Plan.objects.create(code="team", name="Team")
    FeatureFlag.objects.create(code="design_system", name="Design System", limit_type="boolean")

    plan.name = "Team renamed"
    plan.save()

    assert not PlanFeatureFlag.objects.filter(plan=plan, feature_flag__code="design_system").exists()


@pytest.mark.django_db
def test_new_plan_gets_work_items_report_flag_enabled():
    FeatureFlag.objects.create(code="project_report_work_items", name="Work items report", limit_type="boolean")

    plan = Plan.objects.create(code="team", name="Team")

    grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag__code="project_report_work_items")
    assert grant.is_enabled is True
    assert "project_report_work_items" in DEFAULT_ON_FOR_NEW_PLANS


@pytest.mark.django_db
def test_new_plan_gets_workflow_settings_flag_enabled():
    FeatureFlag.objects.create(code="workflow_settings", name="Workflow settings", limit_type="boolean")

    plan = Plan.objects.create(code="team", name="Team")

    grant = PlanFeatureFlag.objects.get(plan=plan, feature_flag__code="workflow_settings")
    assert grant.is_enabled is True
    assert "workflow_settings" in DEFAULT_ON_FOR_NEW_PLANS


@pytest.mark.unit
def test_every_catalogue_flag_is_granted_to_new_plans():
    """A new plan must not silently lack a feature once an operator activates its flag."""
    codes = {getattr(entitlements, name) for name in dir(entitlements) if name.endswith("_FLAG_CODE")}
    codes |= {"design_system", "design_system_template", "analytic", "home_tabs", "workflow_settings"}
    # A number limit cannot be defaulted: a grant without a number is refused anyway.
    codes.discard(entitlements.PROJECT_LIMIT_FLAG_CODE)

    assert codes - set(DEFAULT_ON_FOR_NEW_PLANS) == set()
