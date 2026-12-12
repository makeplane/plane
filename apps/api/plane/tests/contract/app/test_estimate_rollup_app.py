# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A work item with sub-work items takes points, time and cost from their sum, behind a plan flag."""

import importlib
from decimal import Decimal
from unittest import mock

import pytest
from django.apps import apps
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.billing.services.entitlements import ESTIMATE_ROLLUP_FLAG_CODE
from plane.db.models import (
    Estimate,
    EstimatePoint,
    Issue,
    IssueEstimateValue,
    IssueSpendValue,
    IssueWorklog,
    Module,
    ModuleIssue,
    Project,
    ProjectMember,
)
from plane.utils.module_rollup import rollups


@pytest.fixture(autouse=True)
def quiet_tasks():
    with mock.patch("plane.app.views.issue.sub_issue.issue_activity"):
        yield


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Sum", identifier="SUM", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def estimates(project):
    """One estimate per system, points being the primary one, each with the points 2 and 5."""
    made = {}
    for kind in ("points", "categories", "time", "cost"):
        estimate = Estimate.objects.create(name=kind, type=kind, project=project, last_used=True)
        made[kind] = estimate
        for key, value in enumerate(("2", "5"), start=1):
            made[f"{kind}{value}"] = EstimatePoint.objects.create(
                estimate=estimate, project=project, key=key, value=value
            )
    Project.objects.filter(pk=project.pk).update(estimate=made["points"])
    return made


def _issue(project, name, estimates, point=None, parent=None):
    return Issue.objects.create(
        name=name, project=project, parent=parent, estimate_point=estimates[point] if point else None
    )


def _beside(issue, estimates, kind, value):
    IssueEstimateValue.objects.create(
        issue=issue, estimate=estimates[kind], estimate_point=estimates[f"{kind}{value}"], project=issue.project
    )


def _spend(issue, estimates, kind, amount):
    IssueSpendValue.objects.create(issue=issue, estimate=estimates[kind], amount=Decimal(amount), project=issue.project)


def _log(issue, user, seconds):
    """A finished time log: spent time and cost come from these, not from typed values."""
    IssueWorklog.objects.create(
        issue=issue,
        project=issue.project,
        workspace=issue.workspace,
        user=user,
        duration_seconds=seconds,
        is_running=False,
        is_paused=False,
    )


def _url(project, issue, tail):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/{issue.id}/{tail}"


def _refuse():
    FeatureFlag.objects.update_or_create(code=ESTIMATE_ROLLUP_FLAG_CODE, defaults={"name": "sum", "is_active": True})


def _rollup(session_client, project, issue):
    response = session_client.get(_url(project, issue, "estimate-rollup/"))
    assert response.status_code == status.HTTP_200_OK, response.data
    return response.data


@pytest.mark.contract
@pytest.mark.django_db
def test_gaining_a_sub_work_item_clears_the_parents_own_numbers(project, estimates):
    parent = _issue(project, "parent", estimates, "points5")
    _beside(parent, estimates, "time", "5")
    _beside(parent, estimates, "categories", "5")
    _spend(parent, estimates, "cost", "9")

    _issue(project, "child", estimates, "points2", parent=parent)

    parent.refresh_from_db()
    assert parent.estimate_point is None
    kept = IssueEstimateValue.objects.filter(issue=parent).values_list("estimate__type", flat=True)
    assert list(kept) == ["categories"]
    assert not IssueSpendValue.objects.filter(issue=parent).exists()


@pytest.mark.contract
@pytest.mark.django_db
def test_attaching_existing_work_items_clears_the_parent(session_client, project, estimates):
    parent = _issue(project, "parent", estimates, "points5")
    child = _issue(project, "child", estimates, "points2")

    response = session_client.post(
        _url(project, parent, "sub-issues/"), {"sub_issue_ids": [str(child.id)]}, format="json"
    )

    assert response.status_code == status.HTTP_200_OK, response.data
    parent.refresh_from_db()
    assert parent.estimate_point is None


@pytest.mark.contract
@pytest.mark.django_db
def test_the_sum_counts_the_leaves_only(session_client, project, estimates, create_user):
    root = _issue(project, "root", estimates)
    middle = _issue(project, "middle", estimates, parent=root)
    first = _issue(project, "first", estimates, "points5", parent=middle)
    second = _issue(project, "second", estimates, "points2", parent=root)
    _beside(first, estimates, "time", "2")
    # spent time is the logged time of the leaves: 2.5 h and 1 h
    _log(first, create_user, 9000)
    _log(second, create_user, 3600)
    # a value left on a middle item from before must not be counted on top of its sub-work items
    Issue.objects.filter(pk=middle.pk).update(estimate_point=estimates["points5"])

    data = _rollup(session_client, project, root)

    assert data["has_sub_items"] is True
    values = {row["estimate_id"]: (row["estimate"], row["spend"]) for row in data["values"]}
    assert values == {
        estimates["points"].id: ("7", None),
        estimates["time"].id: ("2", "3.5"),
        estimates["cost"].id: (None, None),
    }


@pytest.mark.contract
@pytest.mark.django_db
def test_a_parent_refuses_numbers_but_takes_a_category(session_client, project, estimates):
    parent = _issue(project, "parent", estimates)
    _issue(project, "child", estimates, parent=parent)

    for tail, body in (
        (f"estimate-values/{estimates['time'].id}/", {"estimate_point_id": str(estimates["time2"].id)}),
        (f"spend-values/{estimates['cost'].id}/", {"amount": "3"}),
    ):
        response = session_client.put(_url(project, parent, tail), body, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST, tail
    patched = session_client.patch(
        _url(project, parent, ""), {"estimate_point": str(estimates["points2"].id)}, format="json"
    )
    assert patched.status_code == status.HTTP_400_BAD_REQUEST

    category = session_client.put(
        _url(project, parent, f"estimate-values/{estimates['categories'].id}/"),
        {"estimate_point_id": str(estimates["categories2"].id)},
        format="json",
    )
    assert category.status_code == status.HTTP_200_OK, category.data


@pytest.mark.contract
@pytest.mark.django_db
def test_module_points_do_not_count_a_parent_twice(project, estimates):
    module = Module.objects.create(name="feature", project=project)
    parent = _issue(project, "parent", estimates)
    _issue(project, "child", estimates, "points2", parent=parent)
    Issue.objects.filter(pk=parent.pk).update(estimate_point=estimates["points5"])
    ModuleIssue.objects.create(module=module, issue=parent, project=project)

    assert rollups(project.id, [module.id])[str(module.id)]["total_estimate_points"] == 2.0


@pytest.mark.contract
@pytest.mark.django_db
def test_without_the_plan_a_parent_keeps_and_takes_its_own_numbers(session_client, project, estimates):
    _refuse()
    parent = _issue(project, "parent", estimates, "points5")
    _issue(project, "child", estimates, "points2", parent=parent)

    parent.refresh_from_db()
    assert parent.estimate_point == estimates["points5"]
    assert _rollup(session_client, project, parent) == {"has_sub_items": False, "values": []}
    response = session_client.put(
        _url(project, parent, f"spend-values/{estimates['points'].id}/"),
        {"estimate_point_id": str(estimates["points2"].id)},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK, response.data


@pytest.mark.contract
@pytest.mark.django_db
def test_the_migration_clears_parents_that_already_hold_numbers(project, estimates):
    parent = _issue(project, "parent", estimates)
    child = _issue(project, "child", estimates, "points2", parent=parent)
    lone = _issue(project, "lone", estimates, "points5")
    # values left from before the rule
    Issue.objects.filter(pk=parent.pk).update(estimate_point=estimates["points5"])
    _beside(parent, estimates, "categories", "5")
    _spend(parent, estimates, "cost", "9")

    migration = importlib.import_module("plane.db.migrations.0139_clear_parent_estimates")
    migration.clear_parent_estimates(apps, None)

    held = dict(Issue.objects.filter(pk__in=[parent.pk, child.pk, lone.pk]).values_list("pk", "estimate_point_id"))
    assert held == {parent.pk: None, child.pk: estimates["points2"].pk, lone.pk: estimates["points5"].pk}
    assert IssueEstimateValue.objects.filter(issue=parent).count() == 1
    assert not IssueSpendValue.objects.filter(issue=parent).exists()
