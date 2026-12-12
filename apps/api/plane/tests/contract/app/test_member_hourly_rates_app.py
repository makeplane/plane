# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Members' hourly rates, who may read them, and the cost they put on logged time."""

import importlib
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

import pytest
from django.apps import apps
from rest_framework import status

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag
from plane.billing.services.entitlements import MEMBER_HOURLY_RATE_FLAG_CODE
from plane.db.models import (
    Estimate,
    Issue,
    IssueSpendValue,
    IssueWorklog,
    MemberHourlyRate,
    Project,
    ProjectMember,
    User,
    WorkspaceMember,
)


def _person(workspace, name, role=15):
    user = User.objects.create(email=f"{name}@plane.so", username=name, display_name=name)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


def _project(workspace, identifier, members):
    project = Project.objects.create(name=identifier, identifier=identifier, workspace=workspace)
    for user, role in members:
        ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
    return project


@pytest.fixture
def mate(workspace):
    return _person(workspace, "mate")


def _list_url(workspace):
    return f"/api/workspaces/{workspace.slug}/member-rates/"


def _member_url(workspace, user, rate_id=None):
    tail = f"{rate_id}/" if rate_id else ""
    return f"{_list_url(workspace)}{user.id}/{tail}"


def _set(client, workspace, user, amount="20", currency="USD", since="2026-01-01"):
    return client.post(
        _member_url(workspace, user),
        {"amount": amount, "currency": currency, "effective_from": since},
        format="json",
    )


def _rate(workspace, user, amount, currency="USD", since="2026-01-01"):
    return MemberHourlyRate.objects.create(
        workspace=workspace, member=user, amount=Decimal(amount), currency=currency, effective_from=since
    )


def _refuse():
    FeatureFlag.objects.update_or_create(
        code=MEMBER_HOURLY_RATE_FLAG_CODE, defaults={"name": "rate", "is_active": True}
    )


@pytest.mark.contract
@pytest.mark.django_db
def test_an_admin_sets_views_and_clears_a_rate(session_client, workspace, mate):
    first = _set(session_client, workspace, mate)
    assert first.status_code == status.HTTP_201_CREATED, first.data
    # the same starting day replaces the rate
    again = _set(session_client, workspace, mate, amount="25.5")
    assert (again.status_code, again.data["amount"]) == (status.HTTP_200_OK, "25.50")
    later = _set(session_client, workspace, mate, amount="30", since="2026-06-01")

    listed = session_client.get(_list_url(workspace)).data
    assert listed["can_edit"] is True
    assert [row["amount"] for row in listed["rates"]] == ["30.00", "25.50"]

    removed = session_client.delete(_member_url(workspace, mate, later.data["id"]))
    assert removed.status_code == status.HTTP_204_NO_CONTENT
    assert MemberHourlyRate.objects.count() == 1
    assert session_client.delete(_member_url(workspace, mate)).status_code == status.HTTP_204_NO_CONTENT
    assert MemberHourlyRate.objects.count() == 0
    # a cleared day can be set again
    assert _set(session_client, workspace, mate).status_code == status.HTTP_201_CREATED


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize(
    "payload",
    [
        {"amount": "-1"},
        {"amount": "NaN"},
        {"amount": "abc"},
        {"amount": ""},
        {"currency": "XYZ"},
        {"since": "yesterday"},
    ],
)
def test_bad_rates_are_refused(session_client, workspace, mate, payload):
    assert _set(session_client, workspace, mate, **payload).status_code == status.HTTP_400_BAD_REQUEST
    assert MemberHourlyRate.objects.count() == 0


@pytest.mark.contract
@pytest.mark.django_db
def test_only_members_of_the_workspace_get_a_rate(session_client, workspace):
    stranger = User.objects.create(email="stranger@plane.so", username="stranger")

    assert _set(session_client, workspace, stranger).status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.contract
@pytest.mark.django_db
def test_a_project_admin_reads_only_their_projects_members_and_changes_nothing(api_client, workspace, mate):
    lead = _person(workspace, "lead")
    outsider = _person(workspace, "outsider")
    _project(workspace, "LED", [(lead, 20), (mate, 15)])
    _rate(workspace, mate, "10")
    kept = _rate(workspace, outsider, "99")
    api_client.force_authenticate(user=lead)

    listed = api_client.get(_list_url(workspace))

    assert listed.status_code == status.HTTP_200_OK, listed.data
    assert listed.data["can_edit"] is False
    assert set(listed.data["member_ids"]) == {str(lead.id), str(mate.id)}
    assert [row["member_id"] for row in listed.data["rates"]] == [str(mate.id)]
    assert _set(api_client, workspace, mate).status_code == status.HTTP_403_FORBIDDEN
    assert api_client.delete(_member_url(workspace, outsider, kept.id)).status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("role", [15, 5])
def test_others_cannot_read_rates_not_even_their_own(api_client, workspace, role):
    user = _person(workspace, "plain", role=role)
    _rate(workspace, user, "10")
    api_client.force_authenticate(user=user)

    assert api_client.get(_list_url(workspace)).status_code == status.HTTP_403_FORBIDDEN
    assert _set(api_client, workspace, user).status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_plan_rates_are_closed_but_can_still_be_cleared(session_client, workspace, mate):
    _rate(workspace, mate, "10")
    _refuse()

    assert session_client.get(_list_url(workspace)).status_code == status.HTTP_403_FORBIDDEN
    assert _set(session_client, workspace, mate).status_code == status.HTTP_403_FORBIDDEN
    assert session_client.delete(_member_url(workspace, mate)).status_code == status.HTTP_204_NO_CONTENT


@pytest.mark.unit
@pytest.mark.django_db
def test_the_flag_is_granted_to_every_plan():
    plan = Plan.objects.create(code="rate-plan", name="Plan")
    migration = importlib.import_module("plane.billing.migrations.0020_register_member_hourly_rate_flag")

    migration.register_flag(apps, None)

    assert PlanFeatureFlag.objects.get(plan=plan, feature_flag__code=MEMBER_HOURLY_RATE_FLAG_CODE).is_enabled


# cost spend worked out from logged time


@pytest.fixture
def project(workspace, create_user, mate):
    return _project(workspace, "PAY", [(create_user, 20), (mate, 15)])


@pytest.fixture
def cost(project):
    return Estimate.objects.create(name="cost", type="cost", currency="USD", project=project, last_used=True)


def _log(issue, user, hours, day="2026-03-01", **extra):
    started = datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=dt_timezone.utc)
    return IssueWorklog.objects.create(
        issue=issue, project=issue.project, user=user, start_time=started, duration_seconds=int(hours * 3600), **extra
    )


def _spend_url(issue, tail="spend-values/"):
    return f"/api/workspaces/{issue.project.workspace.slug}/projects/{issue.project_id}/issues/{issue.id}/{tail}"


def _spend(client, issue):
    response = client.get(_spend_url(issue))
    assert response.status_code == status.HTTP_200_OK, response.data
    return response.json()


@pytest.mark.contract
@pytest.mark.django_db
def test_logged_time_is_priced_with_the_rate_of_that_day(session_client, workspace, create_user, mate, project, cost):
    issue = Issue.objects.create(name="work", project=project)
    _rate(workspace, mate, "10", since="2026-01-01")
    _rate(workspace, mate, "20", since="2026-06-01")
    _rate(workspace, create_user, "1000", currency="EUR")
    _log(issue, mate, 2, day="2026-03-01")
    _log(issue, mate, 1.5, day="2026-06-01")
    _log(issue, mate, 1, day="2025-12-01")  # before any rate
    _log(issue, create_user, 3)  # paid in another currency
    _log(issue, mate, 8, is_running=True)  # not finished yet

    [row] = _spend(session_client, issue)

    assert (row["is_auto"], Decimal(str(row["amount"])), row["uncovered_seconds"]) == (True, Decimal("50"), 4 * 3600)


@pytest.mark.contract
@pytest.mark.django_db
def test_rial_rates_and_cost_are_both_in_millions(session_client, workspace, mate, project, cost):
    Estimate.objects.filter(pk=cost.pk).update(currency="IRR")
    issue = Issue.objects.create(name="work", project=project)
    _rate(workspace, mate, "2.5", currency="IRR")
    _log(issue, mate, 2)

    [row] = _spend(session_client, issue)

    assert Decimal(str(row["amount"])) == Decimal("5")


@pytest.mark.contract
@pytest.mark.django_db
def test_a_cost_typed_by_hand_earlier_gives_way_to_the_logged_time(session_client, workspace, mate, project, cost):
    issue = Issue.objects.create(name="work", project=project)
    _rate(workspace, mate, "10")
    _log(issue, mate, 2)
    IssueSpendValue.objects.create(issue=issue, project=project, estimate=cost, amount=Decimal("7"))

    # spend is no longer typed by hand: a value stored before that is ignored
    [row] = _spend(session_client, issue)

    assert row["is_auto"] is True
    assert Decimal(str(row["amount"])) == Decimal("20")


@pytest.mark.contract
@pytest.mark.django_db
def test_a_plain_member_is_not_shown_worked_out_cost(api_client, workspace, mate, project, cost):
    parent = Issue.objects.create(name="parent", project=project)
    child = Issue.objects.create(name="child", project=project, parent=parent)
    _rate(workspace, mate, "10")
    _log(child, mate, 2)
    api_client.force_authenticate(user=mate)

    assert _spend(api_client, child) == []
    rollup = api_client.get(_spend_url(parent, "estimate-rollup/")).json()
    assert [(row["spend"], row.get("is_auto")) for row in rollup["values"]] == [(None, None)]


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_plan_nothing_is_worked_out(session_client, workspace, mate, project, cost):
    issue = Issue.objects.create(name="work", project=project)
    _rate(workspace, mate, "10")
    _log(issue, mate, 2)
    _refuse()

    assert _spend(session_client, issue) == []


@pytest.mark.contract
@pytest.mark.django_db
def test_a_workspace_without_rates_reports_nothing(session_client, workspace, mate, project, cost):
    parent = Issue.objects.create(name="parent", project=project)
    child = Issue.objects.create(name="child", project=project, parent=parent)
    _log(child, mate, 2)
    _rate(workspace, mate, "10")
    session_client.delete(_member_url(workspace, mate))  # cleared rates count as none

    assert _spend(session_client, child) == []
    rollup = session_client.get(_spend_url(parent, "estimate-rollup/")).json()
    assert [(row["spend"], row.get("is_auto")) for row in rollup["values"]] == [(None, None)]


@pytest.mark.contract
@pytest.mark.django_db
def test_a_parent_sums_the_logged_cost_of_its_sub_items(session_client, workspace, mate, project, cost):
    parent = Issue.objects.create(name="parent", project=project)
    typed = Issue.objects.create(name="typed", project=project, parent=parent)
    worked = Issue.objects.create(name="worked", project=project, parent=parent)
    _rate(workspace, mate, "10")
    _log(parent, mate, 50)  # a parent's own time does not count
    _log(typed, mate, 50)  # counts in full, whatever was typed by hand earlier
    _log(worked, mate, 2)
    _log(worked, mate, 1, day="2025-01-01")
    IssueSpendValue.objects.create(issue=typed, project=project, estimate=cost, amount=Decimal("7"))

    assert _spend(session_client, parent) == []
    [row] = session_client.get(_spend_url(parent, "estimate-rollup/")).json()["values"]

    assert (row["spend"], row["is_auto"], row["uncovered_seconds"]) == ("520", True, 3600)
