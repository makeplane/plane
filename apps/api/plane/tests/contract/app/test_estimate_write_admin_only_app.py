# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Estimates are managed by project admins, matching the settings page; members can read them."""

import pytest
from rest_framework import status

from plane.app.permissions import ProjectAdminPermission
from plane.app.views import BulkEstimatePointEndpoint
from plane.db.models import Estimate, EstimatePoint, Project, ProjectMember, WorkspaceMember


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def project(workspace, create_user):
    project = Project.objects.create(name="Estimates", identifier="EST", workspace=workspace)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def estimate(project):
    estimate = Estimate.objects.create(name="Sizes", type="categories", project=project)
    project.estimate = estimate
    project.save()
    return estimate


@pytest.fixture
def point(estimate):
    return EstimatePoint.objects.create(estimate=estimate, project=estimate.project, key=1, value="S")


def _set_roles(project, user, workspace_role, project_role, project_active=True):
    WorkspaceMember.objects.filter(workspace=project.workspace, member=user).update(role=workspace_role)
    ProjectMember.objects.filter(project=project, member=user).update(role=project_role, is_active=project_active)


def _write(client, action, estimate, point):
    estimates = f"/api/workspaces/{estimate.workspace.slug}/projects/{estimate.project_id}/estimates/"
    detail = f"{estimates}{estimate.id}/"
    points = f"{detail}estimate-points/"
    method, url, payload = {
        "create estimate": (
            client.post,
            estimates,
            {"estimate": {"name": "New", "type": "categories"}, "estimate_points": [{"key": 1, "value": "A"}]},
        ),
        "update estimate": (
            client.patch,
            detail,
            {"estimate": {"name": "Renamed"}, "estimate_points": [{"id": str(point.id), "value": "XS"}]},
        ),
        "delete estimate": (client.delete, detail, None),
        "create point": (client.post, points, {"key": 2, "value": "M"}),
        "update point": (client.patch, f"{points}{point.id}/", {"value": "XS"}),
        "delete point": (client.delete, f"{points}{point.id}/", {}),
    }[action]
    return method(url, payload, format="json")


ACTIONS = [
    "create estimate",
    "update estimate",
    "delete estimate",
    "create point",
    "update point",
    "delete point",
]


@pytest.mark.contract
@pytest.mark.parametrize("attributes", [{"action": "update"}, {"action": None}, {}], ids=["unknown", "none", "missing"])
def test_bulk_endpoint_needs_an_admin_unless_the_action_is_a_read(attributes):
    view = BulkEstimatePointEndpoint(**attributes)

    assert [type(permission) for permission in view.get_permissions()] == [ProjectAdminPermission]


@pytest.mark.contract
@pytest.mark.django_db
class TestEstimateWriteAdminOnly:
    @pytest.mark.parametrize("action", ACTIONS)
    @pytest.mark.parametrize(
        "workspace_role, project_role, project_active",
        [(15, 15, True), (15, 5, True), (20, 20, False)],
        ids=["project member", "project guest", "workspace admin removed from the project"],
    )
    def test_non_admin_cannot_write(
        self,
        session_client,
        create_user,
        project,
        estimate,
        point,
        action,
        workspace_role,
        project_role,
        project_active,
    ):
        _set_roles(project, create_user, workspace_role, project_role, project_active)

        response = _write(session_client, action, estimate, point)

        assert response.status_code == status.HTTP_403_FORBIDDEN, response.data
        assert list(Estimate.objects.filter(project=project).values_list("name", flat=True)) == ["Sizes"]
        assert list(EstimatePoint.objects.filter(project=project).values_list("key", "value")) == [(1, "S")]

    @pytest.mark.parametrize("action", ACTIONS)
    @pytest.mark.parametrize(
        "workspace_role, project_role",
        [(15, 20), (20, 15), (20, 5)],
        ids=["project admin", "workspace admin as project member", "workspace admin as project guest"],
    )
    def test_admin_can_write(
        self, session_client, create_user, project, estimate, point, action, workspace_role, project_role
    ):
        _set_roles(project, create_user, workspace_role, project_role)

        response = _write(session_client, action, estimate, point)

        assert status.is_success(response.status_code), response.data

    def test_project_member_can_read(self, session_client, create_user, project, estimate, point):
        _set_roles(project, create_user, workspace_role=15, project_role=15)
        base = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}"

        listed = session_client.get(f"{base}/estimates/")
        retrieved = session_client.get(f"{base}/estimates/{estimate.id}/")
        active_points = session_client.get(f"{base}/project-estimates/")

        assert [row["id"] for row in listed.data] == [estimate.id]
        assert retrieved.data["id"] == estimate.id
        assert [row["id"] for row in active_points.data] == [point.id]

    @pytest.mark.parametrize(
        "project_active, expected",
        [(True, status.HTTP_200_OK), (False, status.HTTP_403_FORBIDDEN)],
        ids=["project guest", "removed from the project"],
    )
    def test_estimate_reads_need_only_an_active_project_membership(
        self, session_client, create_user, project, estimate, project_active, expected
    ):
        _set_roles(project, create_user, workspace_role=15, project_role=5, project_active=project_active)
        url = f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/estimates/"

        assert session_client.get(url).status_code == expected
        assert session_client.get(f"{url}{estimate.id}/").status_code == expected
