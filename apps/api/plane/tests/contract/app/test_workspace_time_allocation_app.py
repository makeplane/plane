# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The workspace summary of planned time per member, across the projects the member is on."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.billing.services import entitlements
from plane.billing.services.entitlements import FEATURE_NOT_IN_PLAN_CODE, TIME_ALLOCATION_FLAG_CODE
from plane.db.models import Project, ProjectMember, User, WorkspaceMember


@pytest.fixture
def person(workspace):
    user = User.objects.create(email="sum@plane.so", username="sum", display_name="sum")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return user


def _join(workspace, name, user, percent, archived=False):
    project = Project.objects.create(
        name=name,
        identifier=name[:5].upper(),
        workspace=workspace,
        archived_at=timezone.now() - timedelta(days=1) if archived else None,
    )
    ProjectMember.objects.create(
        project=project, member=user, workspace=workspace, role=15, time_allocation_percent=percent
    )
    return project


def _get(client, workspace):
    return client.get(f"/api/workspaces/{workspace.slug}/time-allocation/")


@pytest.mark.django_db
def test_sums_shares_across_projects_and_lists_each_one(session_client, workspace, person):
    _join(workspace, "Alpha", person, 30)
    _join(workspace, "Beta", person, 70)

    response = _get(session_client, workspace)

    assert response.status_code == status.HTTP_200_OK
    [row] = response.data["results"]
    assert row["member_id"] == str(person.id)
    assert row["total"] == 100
    assert sorted(p["project_name"] for p in row["projects"]) == ["Alpha", "Beta"]
    assert sorted(p["percent"] for p in row["projects"]) == [30, 70]


@pytest.mark.django_db
def test_leaves_out_unset_shares_and_archived_projects(session_client, workspace, person):
    _join(workspace, "Live", person, 40)
    _join(workspace, "Old", person, 50, archived=True)
    unset = Project.objects.create(name="Unset", identifier="UNSET", workspace=workspace)
    ProjectMember.objects.create(project=unset, member=person, workspace=workspace, role=15)

    response = _get(session_client, workspace)

    [row] = response.data["results"]
    assert row["total"] == 40
    assert [p["project_name"] for p in row["projects"]] == ["Live"]


@pytest.mark.django_db
def test_refused_when_active_and_plan_lacks_it(session_client, workspace, person):
    FeatureFlag.objects.create(code=TIME_ALLOCATION_FLAG_CODE, name="time allocation", is_active=True)
    _join(workspace, "Gated", person, 40)

    response = _get(session_client, workspace)

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["code"] == FEATURE_NOT_IN_PLAN_CODE


@pytest.mark.django_db
def test_allowed_when_active_and_plan_has_it(session_client, workspace, person, monkeypatch):
    FeatureFlag.objects.create(code=TIME_ALLOCATION_FLAG_CODE, name="time allocation", is_active=True)
    monkeypatch.setattr(entitlements, "has_feature", lambda workspace, code: code == TIME_ALLOCATION_FLAG_CODE)
    _join(workspace, "Open", person, 40)

    response = _get(session_client, workspace)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["results"][0]["total"] == 40
