# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A plan that lacks a feature cannot create or edit it, and can still read it.

Each gate has an off case (refused), an inactive-flag case (allowed) and a
granted case (allowed), per the AGENTS.md feature flag rules.
"""

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.billing.models import (
    BillingCycle,
    FeatureFlag,
    Plan,
    PlanFeatureFlag,
    Subscription,
    SubscriptionStatus,
    WorkspaceFeatureFlag,
)
from plane.db.models import APIToken, DeployBoard, Intake, Project, ProjectMember


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Gated",
        identifier="GATE",
        workspace=workspace,
        created_by=create_user,
        cycle_view=True,
        module_view=True,
        issue_views_view=True,
        intake_view=True,
    )
    ProjectMember.objects.create(project=project, workspace=workspace, member=create_user, role=20, is_active=True)
    return project


@pytest.fixture
def plan(db, workspace):
    plan = Plan.objects.create(code="basic", name="Basic")
    Subscription.objects.create(
        user=workspace.owner,
        workspace=workspace,
        plan=plan,
        status=SubscriptionStatus.ACTIVE,
        seats=5,
        cycle=BillingCycle.MONTHLY,
    )
    return plan


def _flag(code, *, active=True):
    # A new plan may already hold a default grant for this code; start from a clean row.
    FeatureFlag.objects.filter(code=code).delete()
    return FeatureFlag.objects.create(code=code, name=code, is_active=active)


def _grant(plan, workspace, flag):
    PlanFeatureFlag.objects.update_or_create(plan=plan, feature_flag=flag, defaults={"is_enabled": True})
    WorkspaceFeatureFlag.objects.update_or_create(
        workspace=workspace, feature_flag=flag, defaults={"is_enabled": True}
    )


def _create_urls(workspace, project):
    base = f"/api/workspaces/{workspace.slug}"
    in_project = f"{base}/projects/{project.id}"
    return {
        "cycles": f"{in_project}/cycles/",
        "modules": f"{in_project}/modules/",
        "views": f"{in_project}/views/",
        "estimates": f"{in_project}/estimates/",
        "intake": f"{in_project}/intake-issues/",
        "webhooks": f"{base}/webhooks/",
    }


WRITE_FEATURES = ["cycles", "modules", "views", "estimates", "intake", "webhooks"]


def _refused_for_plan(response):
    return response.status_code == status.HTTP_403_FORBIDDEN and response.data.get("code") == "feature_not_in_plan"


@pytest.mark.django_db
@pytest.mark.parametrize("code", WRITE_FEATURES)
def test_create_is_refused_when_the_plan_lacks_the_feature(session_client, workspace, project, plan, code):
    _flag(code)

    response = session_client.post(_create_urls(workspace, project)[code], {}, format="json")

    assert _refused_for_plan(response), (response.status_code, response.data)


@pytest.mark.django_db
@pytest.mark.parametrize("code", WRITE_FEATURES)
def test_reading_stays_open_when_the_plan_lacks_the_feature(session_client, workspace, project, plan, code):
    _flag(code)

    response = session_client.get(_create_urls(workspace, project)[code])

    assert not _refused_for_plan(response)


@pytest.mark.django_db
@pytest.mark.parametrize("code", WRITE_FEATURES)
def test_create_is_not_gated_while_the_flag_is_inactive(session_client, workspace, project, plan, code):
    _flag(code, active=False)

    response = session_client.post(_create_urls(workspace, project)[code], {}, format="json")

    assert not _refused_for_plan(response)


@pytest.mark.django_db
@pytest.mark.parametrize("code", WRITE_FEATURES)
def test_create_is_allowed_when_the_plan_grants_the_feature(session_client, workspace, project, plan, code):
    _grant(plan, workspace, _flag(code))

    response = session_client.post(_create_urls(workspace, project)[code], {}, format="json")

    assert not _refused_for_plan(response)


@pytest.mark.django_db
def test_external_api_create_is_refused(workspace, project, plan, create_user):
    _flag("cycles")
    token = APIToken.objects.create(user=create_user, label="t", token="gate-test-token")
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=token.token)

    response = client.post(f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/cycles/", {}, format="json")

    assert _refused_for_plan(response), (response.status_code, response.data)


@pytest.mark.django_db
def test_public_intake_form_is_refused(workspace, project, plan, create_user):
    _flag("intake")
    intake = Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
    board = DeployBoard.objects.create(
        entity_name="project", entity_identifier=project.id, project=project, workspace=workspace, intake=intake
    )
    client = APIClient()
    client.force_authenticate(user=create_user)

    response = client.post(f"/api/public/anchor/{board.anchor}/intakes/{intake.id}/intake-issues/", {}, format="json")

    assert _refused_for_plan(response), (response.status_code, response.data)


@pytest.mark.django_db
def test_favorites_and_display_settings_are_not_gated(session_client, workspace, project, plan):
    _flag("cycles")
    url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/user-favorite-cycles/"

    response = session_client.post(url, {}, format="json")

    assert not _refused_for_plan(response)


ANALYTICS_URLS = ["default-analytics/", "advance-analytics/?tab=overview", "analytic-view/"]


@pytest.mark.django_db
@pytest.mark.parametrize("path", ANALYTICS_URLS)
def test_analytics_reading_is_refused_when_the_plan_lacks_it(session_client, workspace, project, plan, path):
    _flag("analytics")

    response = session_client.get(f"/api/workspaces/{workspace.slug}/{path}")

    assert _refused_for_plan(response), (response.status_code, response.data)


@pytest.mark.django_db
@pytest.mark.parametrize("path", ANALYTICS_URLS)
def test_analytics_is_open_while_the_flag_is_inactive(session_client, workspace, project, plan, path):
    _flag("analytics", active=False)

    response = session_client.get(f"/api/workspaces/{workspace.slug}/{path}")

    assert not _refused_for_plan(response)


@pytest.mark.django_db
def test_project_list_statistics_are_not_part_of_analytics(session_client, workspace, project, plan):
    _flag("analytics")

    response = session_client.get(f"/api/workspaces/{workspace.slug}/project-stats/")

    assert response.status_code == status.HTTP_200_OK
