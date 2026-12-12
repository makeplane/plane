# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Spent time and cost come from logged time: they are read from the logs and never typed in."""

from datetime import date
from decimal import Decimal

import pytest
from rest_framework import status

from plane.db.models import (
    Estimate,
    Issue,
    IssueSpendValue,
    IssueWorklog,
    MemberHourlyRate,
    Project,
    ProjectMember,
)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Logged", identifier="LOG", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def estimates(project):
    return {
        "time": Estimate.objects.create(name="time", type="time", project=project, last_used=True, time_unit="hour"),
        "cost": Estimate.objects.create(name="cost", type="cost", project=project, last_used=True, currency="USD"),
    }


def _issue(project, name="work"):
    return Issue.objects.create(name=name, project=project)


def _log(issue, user, seconds, running=False):
    IssueWorklog.objects.create(
        issue=issue,
        project=issue.project,
        workspace=issue.workspace,
        user=user,
        duration_seconds=seconds,
        is_running=running,
        is_paused=False,
    )


def _rate(project, user, amount="20"):
    MemberHourlyRate.objects.create(
        workspace=project.workspace,
        member=user,
        amount=Decimal(amount),
        currency="USD",
        effective_from=date(2020, 1, 1),
    )


def _url(project, issue, tail):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{issue.id}/{tail}"


def _spend_rows(session_client, project, issue):
    response = session_client.get(_url(project, issue, "spend-values/"))
    assert response.status_code == status.HTTP_200_OK, response.data
    return {row["estimate_id"]: row for row in response.data}


@pytest.mark.contract
@pytest.mark.django_db
def test_spent_time_is_the_finished_logged_time(session_client, project, estimates, create_user):
    issue = _issue(project)
    _log(issue, create_user, 5400)
    _log(issue, create_user, 1800, running=True)

    rows = _spend_rows(session_client, project, issue)

    # the running timer is not counted until it is stopped
    assert Decimal(str(rows[estimates["time"].pk]["amount"])) == Decimal("1.50")
    assert rows[estimates["time"].pk]["is_auto"] is True


@pytest.mark.contract
@pytest.mark.django_db
def test_cost_is_the_logged_time_times_the_rate(session_client, project, estimates, create_user):
    _rate(project, create_user, "20")
    issue = _issue(project)
    _log(issue, create_user, 5400)

    rows = _spend_rows(session_client, project, issue)

    assert Decimal(str(rows[estimates["cost"].pk]["amount"])) == Decimal("30.00")


@pytest.mark.contract
@pytest.mark.django_db
def test_stored_time_and_cost_spend_is_ignored(session_client, project, estimates, create_user):
    issue = _issue(project)
    _log(issue, create_user, 3600)
    # values stored before the rule must not be shown
    IssueSpendValue.objects.create(issue=issue, estimate=estimates["time"], amount=Decimal("9"), project=project)
    IssueSpendValue.objects.create(issue=issue, estimate=estimates["cost"], amount=Decimal("0"), project=project)

    rows = _spend_rows(session_client, project, issue)

    assert Decimal(str(rows[estimates["time"].pk]["amount"])) == Decimal("1.00")
    assert estimates["cost"].pk not in rows


@pytest.mark.contract
@pytest.mark.django_db
def test_time_and_cost_spend_cannot_be_typed(session_client, project, estimates):
    issue = _issue(project)

    for kind, body in (("time", {"amount": "3"}), ("cost", {"amount": "3"})):
        response = session_client.put(_url(project, issue, f"spend-values/{estimates[kind].id}/"), body, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, kind
    assert not IssueSpendValue.objects.filter(issue=issue).exists()
