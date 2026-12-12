# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Adding someone to a project needs an hourly rate in its currency, or a waiver."""

import importlib
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.apps import apps
from rest_framework import status
from rest_framework.test import APIClient

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag
from plane.billing.services.entitlements import (
    MEMBER_HOURLY_RATE_FLAG_CODE,
    MEMBER_RATE_REQUIRED_FLAG_CODE,
    MULTI_CURRENCY_RATE_FLAG_CODE,
)
from plane.db.models import MemberHourlyRate, Project, ProjectMember, User, WorkspaceMember


def _person(workspace, name, role=15):
    user = User.objects.create(email=f"{name}@plane.so", username=name, display_name=name)
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    return user


@pytest.fixture
def mate(workspace):
    return _person(workspace, "mate")


@pytest.fixture
def other(workspace):
    return _person(workspace, "other")


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="PAY", identifier="PAY", workspace=workspace, currency="USD")
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def project_admin(workspace, project):
    """Administers the project without being a workspace admin."""
    user = _person(workspace, "lead")
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=20)
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _rate(workspace, user, currency="USD", since=date(2026, 1, 1), amount="10"):
    MemberHourlyRate.objects.create(
        workspace=workspace, member=user, currency=currency, effective_from=since, amount=Decimal(amount)
    )


def _add(client, project, *entries):
    members = [{"member_id": str(user.id), "role": 15, **extra} for user, extra in entries]
    return client.post(
        f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/members/",
        {"members": members},
        format="json",
    )


def _in_project(project, user):
    return ProjectMember.objects.filter(project=project, member=user, is_active=True).first()


def _refuse(code):
    FeatureFlag.objects.update_or_create(code=code, defaults={"name": code, "is_active": True})


@pytest.mark.contract
@pytest.mark.django_db
class TestMemberRateRequired:
    def test_nobody_is_added_while_one_of_them_has_no_rate(self, session_client, workspace, project, mate, other):
        _rate(workspace, mate)

        response = _add(session_client, project, (mate, {}), (other, {}))

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert response.data["code"] == "MEMBER_RATE_REQUIRED"
        assert response.data["member_ids"] == [str(other.id)]
        assert response.data["currency"] == "USD"
        assert response.data["can_set_rate"] is True
        assert _in_project(project, mate) is None
        assert _in_project(project, other) is None

    def test_a_rate_in_another_currency_does_not_count(self, session_client, workspace, project, mate):
        _rate(workspace, mate, currency="IRR")

        assert _add(session_client, project, (mate, {})).status_code == status.HTTP_400_BAD_REQUEST

    def test_a_rate_that_has_not_started_does_not_count(self, session_client, workspace, project, mate):
        _rate(workspace, mate, since=date.today() + timedelta(days=30))

        assert _add(session_client, project, (mate, {})).status_code == status.HTTP_400_BAD_REQUEST

    def test_a_rate_in_the_project_currency_lets_them_in(self, session_client, workspace, project, mate):
        _rate(workspace, mate)

        response = _add(session_client, project, (mate, {}))

        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert _in_project(project, mate).rate_exempt is False

    def test_a_waived_member_is_added_and_remembered(self, session_client, project, mate):
        response = _add(session_client, project, (mate, {"rate_exempt": True}))

        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert _in_project(project, mate).rate_exempt is True

    def test_guests_need_no_rate(self, session_client, workspace, project):
        guest = _person(workspace, "guest", role=5)

        response = _add(session_client, project, (guest, {"role": 5}))

        assert response.status_code == status.HTTP_201_CREATED, response.data

    def test_someone_already_in_the_project_is_not_asked_again(self, session_client, workspace, project, mate):
        ProjectMember.objects.create(project=project, member=mate, workspace=workspace, role=15)

        assert _add(session_client, project, (mate, {})).status_code == status.HTTP_201_CREATED

    def test_someone_coming_back_is_asked_and_their_old_waiver_is_gone(self, session_client, workspace, project, mate):
        ProjectMember.objects.create(
            project=project, member=mate, workspace=workspace, role=15, is_active=False, rate_exempt=True
        )

        assert _add(session_client, project, (mate, {})).status_code == status.HTTP_400_BAD_REQUEST

        _rate(workspace, mate)
        assert _add(session_client, project, (mate, {})).status_code == status.HTTP_201_CREATED
        assert _in_project(project, mate).rate_exempt is False

    def test_a_workspace_admin_can_give_the_rate_while_adding(self, session_client, workspace, project, mate):
        response = _add(session_client, project, (mate, {"rate_amount": "12.5"}))

        assert response.status_code == status.HTTP_201_CREATED, response.data
        rate = MemberHourlyRate.objects.get(workspace=workspace, member=mate)
        assert (rate.amount, rate.currency) == (Decimal("12.50"), "USD")
        assert rate.effective_from <= date.today() + timedelta(days=1)

    def test_a_bad_amount_adds_nobody(self, session_client, project, mate):
        response = _add(session_client, project, (mate, {"rate_amount": "-1"}))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert _in_project(project, mate) is None
        assert not MemberHourlyRate.objects.exists()

    def test_a_project_admin_may_waive_but_not_set_pay(self, project_admin, project, mate):
        refused = _add(project_admin, project, (mate, {}))
        assert refused.data["can_set_rate"] is False

        assert _add(project_admin, project, (mate, {"rate_amount": "12"})).status_code == status.HTTP_403_FORBIDDEN
        assert not MemberHourlyRate.objects.exists()

        assert _add(project_admin, project, (mate, {"rate_exempt": True})).status_code == status.HTTP_201_CREATED

    @pytest.mark.parametrize("code", [MEMBER_RATE_REQUIRED_FLAG_CODE, MEMBER_HOURLY_RATE_FLAG_CODE])
    def test_a_plan_without_the_feature_asks_for_nothing(self, session_client, project, mate, code):
        _refuse(code)

        assert _add(session_client, project, (mate, {})).status_code == status.HTTP_201_CREATED

    def test_with_one_rate_at_a_time_a_newer_currency_ends_the_older(self, session_client, workspace, project, mate):
        _refuse(MULTI_CURRENCY_RATE_FLAG_CODE)
        _rate(workspace, mate, currency="USD", since=date(2026, 1, 1))
        _rate(workspace, mate, currency="IRR", since=date(2026, 2, 1))

        assert _add(session_client, project, (mate, {})).status_code == status.HTTP_400_BAD_REQUEST

    def test_the_flag_is_granted_to_every_plan(self):
        plan = Plan.objects.create(code="starter", name="Starter")
        migration = importlib.import_module("plane.billing.migrations.0036_register_member_rate_required_flag")

        migration.register_flag(apps, None)

        flag = FeatureFlag.objects.get(code=MEMBER_RATE_REQUIRED_FLAG_CODE)
        assert flag.is_active is False
        assert PlanFeatureFlag.objects.get(plan=plan, feature_flag=flag).is_enabled
