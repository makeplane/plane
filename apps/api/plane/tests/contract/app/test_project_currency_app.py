# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The currency of a project: who sets it, what follows it, and what existing projects get."""

import importlib

import pytest
from django.apps import apps
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.billing.models import FeatureFlag, Plan, PlanFeatureFlag
from plane.app.views.estimate.module_report import WORK_ITEMS_ATTRIBUTE_ID
from plane.billing.services.entitlements import FEATURE_NOT_IN_PLAN_CODE, PROJECT_CURRENCY_FLAG_CODE
from plane.db.models import Estimate, Project, ProjectMember, User, WorkspaceMember

POINTS = [{"key": 0, "value": "5"}, {"key": 1, "value": "10"}]


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Alpha", identifier="ALP", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


def _projects_url(workspace, project=None):
    base = f"/api/workspaces/{workspace.slug}/projects/"
    return f"{base}{project.id}/" if project else base


def _estimates_url(workspace, project, estimate=None):
    base = f"{_projects_url(workspace, project)}estimates/"
    return f"{base}{estimate.id}/" if estimate else base


def _estimate(project, kind, name=None, **fields):
    return Estimate.objects.create(name=name or kind, type=kind, project=project, **fields)


def _refuse():
    FeatureFlag.objects.update_or_create(
        code=PROJECT_CURRENCY_FLAG_CODE, defaults={"name": "currency", "is_active": True}
    )


def _currency_of(project):
    return Project.objects.get(pk=project.pk).currency


def _new_attribute(client, workspace, project, currency):
    return client.post(
        _estimates_url(workspace, project),
        {
            "estimate": {"name": "cost", "type": "cost", "currency": currency, "last_used": True},
            "estimate_points": POINTS,
        },
        format="json",
    )


@pytest.mark.contract
@pytest.mark.django_db
def test_a_new_project_counts_in_rial_unless_told_otherwise(session_client, workspace):
    plain = session_client.post(_projects_url(workspace), {"name": "One", "identifier": "ONE"}, format="json")
    assert plain.status_code == status.HTTP_201_CREATED, plain.data
    assert plain.data["currency"] == "IRR"

    dollar = session_client.post(
        _projects_url(workspace), {"name": "Two", "identifier": "TWO", "currency": "USD"}, format="json"
    )
    assert dollar.status_code == status.HTTP_201_CREATED, dollar.data
    assert dollar.data["currency"] == "USD"


@pytest.mark.contract
@pytest.mark.django_db
def test_a_change_moves_the_cost_attributes_and_nothing_else(session_client, workspace, project):
    active = _estimate(project, "cost", currency="IRR", last_used=True)
    retired = _estimate(project, "cost", name="old cost", currency="USD")
    points = _estimate(project, "points", last_used=True)

    changed = session_client.patch(_projects_url(workspace, project), {"currency": "EUR"}, format="json")

    assert changed.status_code == status.HTTP_200_OK, changed.data
    assert changed.data["currency"] == "EUR"
    currencies = dict(Estimate.objects.filter(project=project).values_list("id", "currency"))
    assert currencies == {active.id: "EUR", retired.id: "EUR", points.id: ""}


@pytest.mark.contract
@pytest.mark.django_db
def test_every_project_payload_carries_the_currency(session_client, workspace, project):
    Project.objects.filter(pk=project.pk).update(currency="AED")

    lite = session_client.get(_projects_url(workspace))
    details = session_client.get(f"{_projects_url(workspace)}details/")
    one = session_client.get(_projects_url(workspace, project))

    assert [row["currency"] for row in lite.data] == ["AED"]
    assert [row["currency"] for row in details.data] == ["AED"]
    assert one.data["currency"] == "AED"


@pytest.mark.contract
@pytest.mark.django_db
def test_an_unsupported_currency_is_refused(session_client, workspace, project):
    answer = session_client.patch(_projects_url(workspace, project), {"currency": "GBP"}, format="json")

    assert answer.status_code == status.HTTP_400_BAD_REQUEST
    assert _currency_of(project) == "IRR"


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.parametrize("role", [15, 5])
def test_a_member_or_guest_cannot_change_it(workspace, project, role):
    user = User.objects.create(email="other@plane.so", username="other")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
    ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
    client = APIClient()
    client.force_authenticate(user=user)

    answer = client.patch(_projects_url(workspace, project), {"currency": "USD"}, format="json")

    assert answer.status_code == status.HTTP_403_FORBIDDEN
    assert _currency_of(project) == "IRR"


@pytest.mark.contract
@pytest.mark.django_db
def test_an_archived_project_keeps_its_currency(session_client, workspace, project):
    Project.objects.filter(pk=project.pk).update(archived_at=timezone.now())

    answer = session_client.patch(_projects_url(workspace, project), {"currency": "USD"}, format="json")

    assert answer.status_code == status.HTTP_400_BAD_REQUEST
    assert _currency_of(project) == "IRR"


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_flag_nothing_changes_the_currency(session_client, workspace, project):
    _refuse()

    change = session_client.patch(_projects_url(workspace, project), {"currency": "USD"}, format="json")
    created = session_client.post(
        _projects_url(workspace), {"name": "Two", "identifier": "TWO", "currency": "USD"}, format="json"
    )

    assert change.status_code == status.HTTP_403_FORBIDDEN
    assert change.data["code"] == FEATURE_NOT_IN_PLAN_CODE
    assert created.status_code == status.HTTP_403_FORBIDDEN
    assert _currency_of(project) == "IRR"
    assert not Project.objects.filter(identifier="TWO").exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_flag_the_rest_of_a_project_still_saves(session_client, workspace, project):
    _refuse()

    saved = session_client.patch(
        _projects_url(workspace, project), {"name": "Renamed", "currency": "IRR"}, format="json"
    )
    created = session_client.post(_projects_url(workspace), {"name": "Two", "identifier": "TWO"}, format="json")

    assert saved.status_code == status.HTTP_200_OK, saved.data
    assert created.status_code == status.HTTP_201_CREATED, created.data


@pytest.mark.contract
@pytest.mark.django_db
def test_a_cost_attribute_is_counted_in_the_projects_currency(session_client, workspace, project):
    refused = _new_attribute(session_client, workspace, project, "USD")
    assert refused.status_code == status.HTTP_400_BAD_REQUEST, refused.data
    assert not Estimate.objects.filter(project=project).exists()

    made = _new_attribute(session_client, workspace, project, "IRR")
    assert made.status_code == status.HTTP_200_OK, made.data

    cost = Estimate.objects.get(project=project)
    point = cost.points.first()
    moved = session_client.patch(
        _estimates_url(workspace, project, cost),
        {"estimate": {"currency": "USD"}, "estimate_points": [{"id": str(point.id), "value": point.value}]},
        format="json",
    )
    assert moved.status_code == status.HTTP_400_BAD_REQUEST, moved.data
    assert Estimate.objects.get(pk=cost.pk).currency == "IRR"


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_flag_the_attributes_choice_becomes_the_projects(session_client, workspace, project):
    _refuse()

    made = _new_attribute(session_client, workspace, project, "USD")

    assert made.status_code == status.HTTP_200_OK, made.data
    assert _currency_of(project) == "USD"


@pytest.mark.contract
@pytest.mark.django_db
def test_the_public_api_reads_the_currency_and_does_not_write_it(api_key_client, workspace, project):
    url = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/"

    changed = api_key_client.patch(url, {"currency": "USD"}, format="json")
    read = api_key_client.get(url)

    assert changed.status_code == status.HTTP_200_OK, changed.data
    assert read.data["currency"] == "IRR"
    assert _currency_of(project) == "IRR"


@pytest.mark.contract
@pytest.mark.django_db
def test_the_module_report_names_the_currency_of_an_attribute(session_client, workspace, project):
    _estimate(project, "cost", currency="IRR", last_used=True)

    report = session_client.get(f"{_projects_url(workspace, project)}module-report/")

    assert report.status_code == status.HTTP_200_OK, report.data
    # the "Work items" count option is not an estimate and carries no currency
    estimates = [attribute for attribute in report.data["attributes"] if attribute["id"] != WORK_ITEMS_ATTRIBUTE_ID]
    assert [attribute["currency"] for attribute in estimates] == ["IRR"]


@pytest.mark.contract
@pytest.mark.django_db
def test_existing_projects_take_the_currency_their_cost_was_counted_in(workspace):
    def made(identifier):
        return Project.objects.create(name=identifier, identifier=identifier, workspace=workspace)

    active, newest, none = made("ACT"), made("NEW"), made("NON")
    _estimate(active, "cost", name="in use", currency="USD", last_used=True)
    other = _estimate(active, "cost", name="later", currency="EUR")
    _estimate(newest, "cost", name="first", currency="AED")
    latest = _estimate(newest, "cost", name="second", currency="CNY")
    deleted = _estimate(none, "cost", currency="RUB")
    Estimate.objects.filter(pk=deleted.pk).update(deleted_at=timezone.now())
    points = _estimate(active, "points", last_used=True)

    migration = importlib.import_module("plane.db.migrations.0146_project_currency")
    migration.backfill_project_currency(apps, None)

    assert [_currency_of(row) for row in (active, newest, none)] == ["USD", "CNY", "IRR"]
    assert Estimate.objects.get(pk=other.pk).currency == "USD"
    assert Estimate.objects.get(pk=latest.pk).currency == "CNY"
    assert Estimate.objects.get(pk=points.pk).currency == ""


@pytest.mark.contract
@pytest.mark.django_db
def test_the_flag_is_granted_to_every_plan():
    plans = [Plan.objects.create(name=name, code=name) for name in ("free", "pro")]
    migration = importlib.import_module("plane.billing.migrations.0034_register_project_currency_flag")

    migration.register_flag(apps, None)

    flag = FeatureFlag.objects.get(code=PROJECT_CURRENCY_FLAG_CODE)
    assert flag.is_active is False
    granted = PlanFeatureFlag.objects.filter(feature_flag=flag, is_enabled=True, plan__in=plans)
    assert granted.count() == len(plans)
