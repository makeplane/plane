# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A project admin sets a member's time allocation on a project; the plan may refuse the write."""

import pytest
from rest_framework import status

from plane.billing.models import FeatureFlag
from plane.billing.services import entitlements
from plane.billing.services.entitlements import FEATURE_NOT_IN_PLAN_CODE, TIME_ALLOCATION_FLAG_CODE
from plane.db.models import Project, ProjectMember, User, WorkspaceMember


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="TA", identifier="TA", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def row(workspace, project):
    user = User.objects.create(email="ta@plane.so", username="ta", display_name="ta")
    WorkspaceMember.objects.create(workspace=workspace, member=user, role=15)
    return ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=15)


def _patch(client, project, membership, data):
    return client.patch(
        f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/members/{membership.id}/",
        data,
        format="json",
    )


@pytest.mark.django_db
def test_write_allowed_when_flag_row_missing(session_client, project, row):
    response = _patch(session_client, project, row, {"time_allocation_percent": 40})

    assert response.status_code == status.HTTP_200_OK
    row.refresh_from_db()
    assert row.time_allocation_percent == 40


@pytest.mark.django_db
def test_write_refused_when_active_and_plan_lacks_it(session_client, project, row):
    FeatureFlag.objects.create(code=TIME_ALLOCATION_FLAG_CODE, name="time allocation", is_active=True)

    response = _patch(session_client, project, row, {"time_allocation_percent": 40})

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["code"] == FEATURE_NOT_IN_PLAN_CODE
    row.refresh_from_db()
    assert row.time_allocation_percent is None


@pytest.mark.django_db
def test_write_allowed_when_active_and_plan_has_it(session_client, project, row, monkeypatch):
    FeatureFlag.objects.create(code=TIME_ALLOCATION_FLAG_CODE, name="time allocation", is_active=True)
    monkeypatch.setattr(entitlements, "has_feature", lambda workspace, code: code == TIME_ALLOCATION_FLAG_CODE)

    response = _patch(session_client, project, row, {"time_allocation_percent": 40})

    assert response.status_code == status.HTTP_200_OK
    row.refresh_from_db()
    assert row.time_allocation_percent == 40


@pytest.mark.django_db
@pytest.mark.parametrize("value", [-1, 101])
def test_out_of_range_is_refused(session_client, project, row, value):
    response = _patch(session_client, project, row, {"time_allocation_percent": value})

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    row.refresh_from_db()
    assert row.time_allocation_percent is None
