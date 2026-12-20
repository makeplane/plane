# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The cost and the capacity figures of the company dashboard."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from plane.billing.models import FeatureFlag, Plan
from plane.db.models import (
    Estimate,
    EstimatePoint,
    Issue,
    IssueAssignee,
    IssueWorklog,
    MemberHourlyRate,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)

URL = "/api/users/me/company-dashboard/"
DAYS = 30


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Alpha", identifier="ALP", workspace=workspace, created_by=create_user, currency="USD"
    )
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def started(project):
    return State.objects.create(name="started", group="started", project=project, workspace=project.workspace)


@pytest.fixture
def cost_estimate(project):
    estimate = Estimate.objects.create(
        name="cost", type="cost", currency="USD", last_used=True, project=project, workspace=project.workspace
    )
    Project.objects.filter(pk=project.pk).update(estimate=estimate)
    return estimate


def _point(estimate, value, key):
    return EstimatePoint.objects.create(
        estimate=estimate, value=value, key=key, project=estimate.project, workspace=estimate.workspace
    )


def _member(workspace, name, role=15):
    user = User.objects.create(email=f"{name}@plane.so", username=name, display_name=name)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def _rate(workspace, user, amount, currency="USD"):
    MemberHourlyRate.objects.create(
        workspace=workspace, member=user, amount=Decimal(amount), currency=currency, effective_from=date(2020, 1, 1)
    )


def _log(issue, user, hours, days_ago=1):
    IssueWorklog.objects.create(
        issue=issue,
        user=user,
        duration_seconds=int(hours * 3600),
        project=issue.project,
        workspace=issue.workspace,
        start_time=timezone.now() - timedelta(days=days_ago),
        is_running=False,
        is_paused=False,
    )


def _rows(data):
    return {row["display_name"]: row for row in data["members"]}


@pytest.mark.django_db
def test_budget_and_actual_of_a_cost_project(session_client, workspace, project, started, cost_estimate):
    ali = _member(workspace, "ali")
    _rate(workspace, ali, "20")
    spent = Issue.objects.create(
        name="spent", project=project, state=started, estimate_point=_point(cost_estimate, "100", 1)
    )
    Issue.objects.create(name="not yet", project=project, state=started, estimate_point=_point(cost_estimate, "50", 2))
    _log(spent, ali, 2)

    data = session_client.get(URL, {"days": DAYS}).data

    assert data["columns"]["cost"] is True
    assert data["cost"]["currencies"] == [
        {"currency": "USD", "budget": 150.0, "actual": 40.0, "unpriced_seconds": 0},
    ]
    (row,) = data["cost"]["projects"]
    assert (row["budget"], row["actual"], row["used_percent"], row["unvalued_items"]) == (150.0, 40.0, 27, 0)


@pytest.mark.django_db
def test_hours_without_a_rate_are_counted_not_priced(session_client, workspace, project, started, cost_estimate):
    ali = _member(workspace, "ali")
    _log(Issue.objects.create(name="i", project=project, state=started), ali, 1)

    data = session_client.get(URL, {"days": DAYS}).data

    assert data["cost"]["currencies"] == [
        {"currency": "USD", "budget": None, "actual": 0.0, "unpriced_seconds": 3600},
    ]
    assert data["cost"]["projects"][0]["used_percent"] is None


@pytest.mark.django_db
def test_totals_are_kept_apart_by_currency(session_client, workspace, project, started):
    ali = _member(workspace, "ali")
    _rate(workspace, ali, "20", currency="USD")
    _rate(workspace, ali, "1000000", currency="IRR")
    rial = Project.objects.create(name="Rial", identifier="RIA", workspace=workspace, currency="IRR")
    ProjectMember.objects.create(project=rial, member=ali, workspace=workspace, role=15)
    _log(Issue.objects.create(name="a", project=project, state=started), ali, 1)
    _log(
        Issue.objects.create(
            name="b",
            project=rial,
            state=State.objects.create(name="s", group="started", project=rial, workspace=workspace),
        ),
        ali,
        1,
    )

    currencies = {
        row["currency"]: row["actual"] for row in session_client.get(URL, {"days": DAYS}).data["cost"]["currencies"]
    }

    assert currencies == {"USD": 20.0, "IRR": 1000000.0}


@pytest.mark.django_db
def test_cost_is_refused_when_the_plan_lacks_its_flag(session_client, project):
    # the plan exists first, so the default grant does not grant the new flag by itself
    Plan.objects.create(code="free", name="Free", is_active=True)
    FeatureFlag.objects.update_or_create(
        code="company_dashboard_cost", defaults={"name": "c", "limit_type": "boolean", "is_active": True}
    )

    data = session_client.get(URL, {"days": DAYS}).data

    assert data["cost"] is None
    assert data["columns"]["cost"] is False


@pytest.mark.django_db
def test_capacity_is_allocation_against_logged_time(session_client, workspace, project, started):
    ali = _member(workspace, "ali")
    ProjectMember.objects.create(project=project, member=ali, workspace=workspace, role=15, time_allocation_percent=50)
    _log(Issue.objects.create(name="i", project=project, state=started), ali, 10)

    row = _rows(session_client.get(URL, {"days": DAYS}).data)["ali"]

    # 30 days of a 5-day week, 8 hours a day, at half time
    assert row["allocated_percent"] == 50
    assert row["capacity_hours"] == pytest.approx(30 * 5 / 7 * 8 * 0.5, abs=0.01)
    assert row["utilization_percent"] == 12


@pytest.mark.django_db
def test_allocation_adds_up_across_projects(session_client, workspace, project, started):
    ali = _member(workspace, "ali")
    second = Project.objects.create(name="Beta", identifier="BET", workspace=workspace)
    ProjectMember.objects.create(project=project, member=ali, workspace=workspace, role=15, time_allocation_percent=50)
    ProjectMember.objects.create(project=second, member=ali, workspace=workspace, role=15, time_allocation_percent=70)

    row = _rows(session_client.get(URL, {"days": DAYS}).data)["ali"]

    assert row["allocated_percent"] == 120


@pytest.mark.django_db
def test_a_person_without_allocation_has_no_capacity(session_client, workspace, project):
    _member(workspace, "ali")

    row = _rows(session_client.get(URL, {"days": DAYS}).data)["ali"]

    assert row["allocated_percent"] is None
    assert row["capacity_hours"] is None
    assert row["utilization_percent"] is None


@pytest.mark.django_db
def test_open_work_per_person(session_client, workspace, project, started):
    ali = _member(workspace, "ali")
    for name in ("one", "two"):
        issue = Issue.objects.create(name=name, project=project, state=started)
        IssueAssignee.objects.create(issue=issue, assignee=ali, project=project, workspace=workspace)

    assert _rows(session_client.get(URL, {"days": DAYS}).data)["ali"]["open"] == 2


@pytest.mark.django_db
def test_cost_per_person_is_read_by_admins_only(
    session_client, workspace, project, started, cost_estimate, monkeypatch
):
    ali = _member(workspace, "ali")
    _rate(workspace, ali, "20")
    _log(Issue.objects.create(name="i", project=project, state=started), ali, 2)

    shown = _rows(session_client.get(URL, {"days": DAYS}).data)["ali"]["cost"]
    monkeypatch.setattr("plane.utils.company_dashboard.visible_rate_member_ids", lambda user, ws: set())
    hidden = _rows(session_client.get(URL, {"days": DAYS}).data)["ali"]["cost"]

    assert shown == [{"currency": "USD", "amount": 40.0}]
    assert hidden is None


@pytest.mark.django_db
def test_capacity_is_refused_when_the_plan_lacks_its_flag(session_client, workspace, project, monkeypatch):
    ali = _member(workspace, "ali")
    ProjectMember.objects.create(project=project, member=ali, workspace=workspace, role=15, time_allocation_percent=50)
    monkeypatch.setattr(
        "plane.utils.company_dashboard.company_dashboard_capacity_rejection", lambda ws: {"code": "feature_not_in_plan"}
    )

    data = session_client.get(URL, {"days": DAYS}).data

    assert data["columns"]["capacity"] is False
    assert _rows(data)["ali"]["allocated_percent"] is None
