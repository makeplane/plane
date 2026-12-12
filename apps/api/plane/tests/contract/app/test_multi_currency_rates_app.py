# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A member's hourly rates in several currencies at the same time."""

import importlib
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

import pytest
from django.apps import apps
from rest_framework import status

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag
from plane.billing.services.entitlements import MULTI_CURRENCY_RATE_FLAG_CODE
from plane.db.models import (
    Estimate,
    Issue,
    IssueWorklog,
    MemberHourlyRate,
    Project,
    ProjectMember,
    User,
    WorkspaceMember,
)


@pytest.fixture
def mate(workspace):
    user = User.objects.create(email="mate@plane.so", username="mate", display_name="mate")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


@pytest.fixture
def project(workspace, create_user, mate):
    project = Project.objects.create(name="PAY", identifier="PAY", workspace=workspace)
    for user, role in ((create_user, 20), (mate, 15)):
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
    return project


@pytest.fixture
def cost(project):
    return Estimate.objects.create(name="cost", type="cost", currency="USD", project=project, last_used=True)


def _refuse():
    FeatureFlag.objects.update_or_create(
        code=MULTI_CURRENCY_RATE_FLAG_CODE, defaults={"name": "multi", "is_active": True}
    )


def _list_url(workspace):
    return f"/api/workspaces/{workspace.slug}/member-rates/"


def _set(client, workspace, user, amount, currency, since="2026-01-01"):
    response = client.post(
        f"{_list_url(workspace)}{user.id}/",
        {"amount": amount, "currency": currency, "effective_from": since},
        format="json",
    )
    assert response.status_code in (status.HTTP_200_OK, status.HTTP_201_CREATED), response.data


def _rates(client, workspace, user):
    data = client.get(_list_url(workspace)).json()
    return sorted(
        (row["currency"], Decimal(row["amount"]), row["effective_from"])
        for row in data["rates"]
        if row["member_id"] == str(user.id)
    )


def _cost_of_two_hours(client, project, user, day="2026-07-01"):
    issue = Issue.objects.create(name="work", project=project)
    started = datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=dt_timezone.utc)
    IssueWorklog.objects.create(issue=issue, project=project, user=user, start_time=started, duration_seconds=7200)
    response = client.get(
        f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{issue.id}/spend-values/"
    )
    assert response.status_code == status.HTTP_200_OK, response.data
    [row] = response.json()
    return (None if row["amount"] is None else Decimal(str(row["amount"]))), row["uncovered_seconds"]


@pytest.mark.contract
@pytest.mark.django_db
def test_a_member_holds_a_rate_in_each_currency_at_once(session_client, workspace, mate):
    _set(session_client, workspace, mate, "10", "USD")
    _set(session_client, workspace, mate, "30000000", "IRR")

    assert _rates(session_client, workspace, mate) == [
        ("IRR", Decimal("30000000"), "2026-01-01"),
        ("USD", Decimal("10"), "2026-01-01"),
    ]
    assert session_client.get(_list_url(workspace)).json()["multi_currency"] is True


@pytest.mark.contract
@pytest.mark.django_db
def test_setting_a_day_again_replaces_only_that_currency(session_client, workspace, mate):
    _set(session_client, workspace, mate, "10", "USD")
    _set(session_client, workspace, mate, "30000000", "IRR")
    _set(session_client, workspace, mate, "12", "USD")

    assert _rates(session_client, workspace, mate) == [
        ("IRR", Decimal("30000000"), "2026-01-01"),
        ("USD", Decimal("12"), "2026-01-01"),
    ]


@pytest.mark.contract
@pytest.mark.django_db
def test_cost_is_worked_out_with_the_rate_of_the_project_currency(session_client, workspace, mate, project, cost):
    _set(session_client, workspace, mate, "10", "USD")
    _set(session_client, workspace, mate, "30000000", "IRR")

    assert _cost_of_two_hours(session_client, project, mate) == (Decimal("20"), 0)
    Estimate.objects.filter(pk=cost.pk).update(currency="IRR")
    assert _cost_of_two_hours(session_client, project, mate) == (Decimal("60000000"), 0)


@pytest.mark.contract
@pytest.mark.django_db
def test_a_newer_rate_in_another_currency_does_not_end_a_rate(session_client, workspace, mate, project, cost):
    _set(session_client, workspace, mate, "10", "USD", since="2026-01-01")
    _set(session_client, workspace, mate, "30000000", "IRR", since="2026-06-01")

    assert _cost_of_two_hours(session_client, project, mate) == (Decimal("20"), 0)


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_plan_a_day_has_one_rate(session_client, workspace, mate):
    _refuse()
    _set(session_client, workspace, mate, "10", "USD")
    _set(session_client, workspace, mate, "30000000", "IRR")

    assert _rates(session_client, workspace, mate) == [("IRR", Decimal("30000000"), "2026-01-01")]
    assert session_client.get(_list_url(workspace)).json()["multi_currency"] is False


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_plan_the_newest_rate_ends_the_others(session_client, workspace, mate, project, cost):
    _set(session_client, workspace, mate, "10", "USD", since="2026-01-01")
    _set(session_client, workspace, mate, "30000000", "IRR", since="2026-06-01")
    _refuse()

    assert _cost_of_two_hours(session_client, project, mate) == (None, 7200)


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_plan_rates_kept_from_before_still_work(session_client, workspace, mate, project, cost):
    _set(session_client, workspace, mate, "10", "USD")
    _set(session_client, workspace, mate, "30000000", "IRR")
    _refuse()

    # both start the same day: the project's currency is taken
    assert _cost_of_two_hours(session_client, project, mate) == (Decimal("20"), 0)
    _set(session_client, workspace, mate, "15", "USD")
    assert _rates(session_client, workspace, mate) == [("USD", Decimal("15"), "2026-01-01")]


@pytest.mark.unit
@pytest.mark.django_db
def test_the_flag_is_granted_to_every_plan():
    plan = Plan.objects.create(code="team", name="team")
    migration = importlib.import_module("plane.billing.migrations.0035_register_multi_currency_hourly_rate_flag")

    migration.register_flag(apps, None)

    assert PlanFeatureFlag.objects.get(plan=plan, feature_flag__code=MULTI_CURRENCY_RATE_FLAG_CODE).is_enabled
    assert MemberHourlyRate.objects.count() == 0
