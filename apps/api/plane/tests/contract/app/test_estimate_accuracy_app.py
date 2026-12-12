# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only

"""How accurate a project's estimates were, read by the project dashboard."""

from datetime import date
from decimal import Decimal

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag, Plan
from plane.db.models import (
    Estimate,
    EstimatePoint,
    Issue,
    IssueEstimateValue,
    IssueSpendValue,
    IssueWorklog,
    MemberHourlyRate,
    Project,
    ProjectMember,
    State,
    User,
    WorkspaceMember,
)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Accuracy", identifier="ACC", workspace=workspace, created_by=create_user)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def states(project):
    return {
        group: State.objects.create(name=group, group=group, project=project, workspace=project.workspace)
        for group in ("started", "completed")
    }


@pytest.fixture
def points(project):
    estimate = _estimate(project, "points")
    project.estimate = estimate
    project.save()
    return estimate


def _scope(project):
    return {"project": project, "workspace": project.workspace}


def _estimate(project, kind, **fields):
    return Estimate.objects.create(name=kind, type=kind, last_used=True, **_scope(project), **fields)


def _point(estimate, value, key=1):
    return EstimatePoint.objects.create(estimate=estimate, value=value, key=key, **_scope(estimate.project))


def _issue(project, state, name="item", **fields):
    return Issue.objects.create(name=name, project=project, state=state, **fields)


def _secondary(issue, estimate, point):
    IssueEstimateValue.objects.create(issue=issue, estimate=estimate, estimate_point=point, **_scope(issue.project))


def _spend(issue, estimate, point):
    IssueSpendValue.objects.create(issue=issue, estimate=estimate, estimate_point=point, **_scope(issue.project))


def _log(issue, user, hours):
    IssueWorklog.objects.create(
        issue=issue,
        user=user,
        duration_seconds=int(hours * 3600),
        is_running=False,
        is_paused=False,
        **_scope(issue.project),
    )


def _url(project):
    return f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/estimate-accuracy/"


def _demote(project, user, role):
    ProjectMember.objects.filter(project=project, member=user).update(role=role)
    WorkspaceMember.objects.filter(workspace=project.workspace, member=user).update(role=role)


@pytest.mark.django_db
def test_compares_primary_points_with_picked_spend(session_client, project, states, points):
    five, eight = _point(points, "5", 1), _point(points, "8", 2)
    done = _issue(project, states["completed"], name="done", estimate_point=five)
    unfinished = _issue(project, states["started"], estimate_point=five)
    _spend(done, points, eight)
    _spend(unfinished, points, eight)

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["selected_attribute_id"] == str(points.id)
    assert response.data["visible"] is True
    assert response.data["project_identifier"] == "ACC"
    assert response.data["attributes"] == [
        {
            "id": str(points.id),
            "name": "points",
            "type": "points",
            "is_primary": True,
            "time_unit": "",
            "currency": "",
        }
    ]
    report = response.data["report"]
    assert (report["completed"], report["measured"], report["over"]) == (1, 1, 1)
    assert report["largest_misses"][0] == {
        "id": str(done.id),
        "name": "done",
        "sequence_id": done.sequence_id,
        "estimate": "5",
        "spend": "8",
        "deviation_percent": 60,
        "steps": None,
    }


@pytest.mark.django_db
@pytest.mark.parametrize("is_primary", [True, False])
def test_categories_compare_places_on_the_scale(session_client, project, states, is_primary):
    categories = _estimate(project, "categories")
    small, large = _point(categories, "S", 2), _point(categories, "L", 4)
    if is_primary:
        project.estimate = categories
        project.save()
    issue = _issue(project, states["completed"], estimate_point=small if is_primary else None)
    if not is_primary:
        _secondary(issue, categories, small)
    _spend(issue, categories, large)

    report = session_client.get(_url(project), {"estimate_id": str(categories.id)}).data["report"]

    assert (report["measured"], report["over"]) == (1, 1)
    assert report["largest_misses"][0]["steps"] == 2
    assert report["total_deviation_percent"] is None

@pytest.mark.django_db
def test_reads_a_secondary_attribute_and_logged_time(session_client, project, states, points, create_user):
    time = _estimate(project, "time", time_unit="hour")
    issue = _issue(project, states["completed"])
    _secondary(issue, time, _point(time, "4"))
    _log(issue, create_user, 3)
    _log(issue, create_user, 1)

    response = session_client.get(_url(project), {"estimate_id": str(time.id)})

    report = response.data["report"]
    assert (report["measured"], report["accurate"]) == (1, 1)
    assert report["by_estimate"][0]["label"] == "4"


@pytest.mark.django_db
def test_leaves_out_parents_under_rollup(session_client, project, states, points):
    five = _point(points, "5")
    parent = _issue(project, states["completed"], estimate_point=five)
    child = _issue(project, states["completed"], estimate_point=five, parent=parent)
    _spend(parent, points, five)
    _spend(child, points, five)

    response = session_client.get(_url(project))

    assert response.data["report"]["completed"] == 1


@pytest.mark.django_db
def test_partly_priced_cost_has_no_spend(session_client, project, states, points, create_user):
    cost = _estimate(project, "cost", currency="USD")
    hundred = _point(cost, "100")
    unrated = User.objects.create(email="unrated@plane.so", username="unrated")
    MemberHourlyRate.objects.create(
        workspace=project.workspace,
        member=create_user,
        amount=Decimal("20"),
        currency="USD",
        effective_from=date(2020, 1, 1),
    )
    priced = _issue(project, states["completed"])
    partly = _issue(project, states["completed"])
    _secondary(priced, cost, hundred)
    _secondary(partly, cost, hundred)
    _log(priced, create_user, 5)
    _log(partly, create_user, 1)
    _log(partly, unrated, 1)

    report = session_client.get(_url(project), {"estimate_id": str(cost.id)}).data["report"]

    assert (report["measured"], report["accurate"]) == (1, 1)
    assert report["without_spend"] == 1


@pytest.mark.django_db
def test_cost_is_hidden_from_a_member(session_client, project, states, points, create_user):
    cost = _estimate(project, "cost", currency="USD")
    _demote(project, create_user, 15)

    response = session_client.get(_url(project), {"estimate_id": str(cost.id)})

    assert response.status_code == status.HTTP_200_OK
    assert response.data["visible"] is False
    assert response.data["report"] is None


@pytest.mark.django_db
def test_guest_counts_only_own_items(session_client, project, states, points, create_user):
    other = User.objects.create(email="other@plane.so", username="other")
    own = _issue(project, states["completed"])
    theirs = _issue(project, states["completed"])
    Issue.objects.filter(pk=own.pk).update(created_by=create_user)
    Issue.objects.filter(pk=theirs.pk).update(created_by=other)
    _demote(project, create_user, 5)

    response = session_client.get(_url(project))

    assert response.data["report"]["completed"] == 1


@pytest.mark.django_db
def test_unknown_attribute_is_rejected(session_client, project, points):
    response = session_client.get(_url(project), {"estimate_id": "00000000-0000-0000-0000-000000000000"})

    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_no_active_attribute(session_client, project):
    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["attributes"] == []
    assert response.data["selected_attribute_id"] is None
    assert response.data["report"] is None


@pytest.mark.django_db
@pytest.mark.parametrize("code", ["estimate_accuracy", "estimate_spend"])
def test_refused_without_either_flag(session_client, project, points, code):
    # the plan exists first, so the default grant signal does not grant the new flag by itself
    Plan.objects.create(code="free", name="Free", is_active=True)
    FeatureFlag.objects.update_or_create(code=code, defaults={"name": code, "limit_type": "boolean", "is_active": True})

    response = session_client.get(_url(project))

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["code"] == "feature_not_in_plan"
