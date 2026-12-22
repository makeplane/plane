# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The v1 estimate views follow the app API: project admins write, members read."""

import pytest
from django.urls import include, path
from rest_framework import status

from plane.db.models import Estimate, EstimatePoint, Project, ProjectMember, WorkspaceMember

# plane.api.urls does not include the estimate routes, so mount them for these tests only
urlpatterns = [path("api/v1/", include("plane.api.urls.estimate"))]
pytestmark = [pytest.mark.urls(__name__), pytest.mark.contract, pytest.mark.django_db]


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Estimates", identifier="EST", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def estimate(project):
    return Estimate.objects.create(name="Sizes", type="categories", project=project)


@pytest.fixture
def point(estimate):
    return EstimatePoint.objects.create(estimate=estimate, project=estimate.project, key=1, value="S")


@pytest.fixture
def as_member(project, create_user):
    WorkspaceMember.objects.filter(workspace=project.workspace, member=create_user).update(role=15)
    ProjectMember.objects.filter(project=project, member=create_user).update(role=15)


def _estimates_url(project):
    return f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}/estimates/"


def _write(client, action, estimate, point):
    estimates = _estimates_url(estimate.project)
    points = f"{estimates}{estimate.id}/estimate-points/"
    method, url, payload = {
        "update estimate": (client.patch, estimates, {"name": "Renamed"}),
        "delete estimate": (client.delete, estimates, None),
        "create points": (client.post, points, [{"key": 2, "value": "M"}]),
        "update point": (client.patch, f"{points}{point.id}/", {"value": "XS"}),
        "delete point": (client.delete, f"{points}{point.id}/", None),
    }[action]
    return method(url, payload, format="json")


ACTIONS = ["update estimate", "delete estimate", "create points", "update point", "delete point"]


@pytest.mark.parametrize("action", ACTIONS)
def test_project_member_cannot_write(api_key_client, project, estimate, point, as_member, action):
    response = _write(api_key_client, action, estimate, point)

    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
    assert list(Estimate.objects.filter(project=project).values_list("name", flat=True)) == ["Sizes"]
    assert list(EstimatePoint.objects.filter(project=project).values_list("key", "value")) == [(1, "S")]


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize(
    "workspace_role, project_role", [(15, 20), (20, 5)], ids=["project admin", "workspace admin as project guest"]
)
def test_admin_can_write(api_key_client, create_user, project, estimate, point, action, workspace_role, project_role):
    WorkspaceMember.objects.filter(workspace=project.workspace, member=create_user).update(role=workspace_role)
    ProjectMember.objects.filter(project=project, member=create_user).update(role=project_role)

    response = _write(api_key_client, action, estimate, point)

    assert status.is_success(response.status_code), response.data


def test_project_member_cannot_create_estimate(api_key_client, project, as_member):
    response = api_key_client.post(_estimates_url(project), {"name": "New", "type": "categories"}, format="json")

    assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
    assert not Estimate.objects.filter(project=project).exists()


def test_project_admin_can_create_estimate(api_key_client, project):
    response = api_key_client.post(_estimates_url(project), {"name": "New", "type": "categories"}, format="json")

    assert response.status_code == status.HTTP_201_CREATED, response.data


def test_project_member_can_read(api_key_client, project, estimate, point, as_member):
    estimates = _estimates_url(project)

    assert api_key_client.get(estimates).status_code == status.HTTP_200_OK
    assert api_key_client.get(f"{estimates}{estimate.id}/estimate-points/").status_code == status.HTTP_200_OK
