# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""While auto-close is on, a project's ``default_state`` is a cancelled state or null.

Every case runs against the app API and the public API, which share the check.
"""

import pytest
from rest_framework import status

from plane.db.models import Project, State
from plane.tests.factories import ProjectFactory, ProjectMemberFactory

GROUPS = ["backlog", "unstarted", "started", "completed", "cancelled"]


@pytest.fixture(autouse=True)
def _no_background_tasks(mock_celery):
    yield


@pytest.fixture
def project(workspace, create_user):
    project = ProjectFactory(workspace=workspace, identifier="MINE")
    ProjectMemberFactory(project=project, member=create_user, role=20)
    return project


@pytest.fixture(params=[("session_client", "/api"), ("api_key_client", "/api/v1")], ids=["app", "v1"])
def update(request, workspace, project):
    """Store a starting point, PATCH the project, and return the response. States are given by their group."""
    client_name, prefix = request.param
    client = request.getfixturevalue(client_name)
    states = {group: State.objects.create(name=group, group=group, project=project) for group in GROUPS}
    states[None] = None

    def _update(close_in, stored, data):
        Project.objects.filter(pk=project.pk).update(close_in=close_in, default_state=states[stored])
        if data.get("default_state"):
            data = {**data, "default_state": str(states[data["default_state"]].id)}
        response = client.patch(f"{prefix}/workspaces/{workspace.slug}/projects/{project.id}/", data, format="json")
        project.refresh_from_db()
        return response

    return _update


def _group(project):
    return project.default_state and project.default_state.group


@pytest.mark.contract
@pytest.mark.django_db
class TestProjectAutoCloseState:
    @pytest.mark.parametrize(
        "close_in, stored, data",
        [
            pytest.param(1, "cancelled", {"default_state": "backlog"}, id="set-backlog-while-on"),
            pytest.param(1, "cancelled", {"default_state": "unstarted"}, id="set-unstarted-while-on"),
            pytest.param(1, "cancelled", {"default_state": "started"}, id="set-started-while-on"),
            pytest.param(1, "cancelled", {"default_state": "completed"}, id="set-completed-while-on"),
            pytest.param(0, None, {"close_in": 1, "default_state": "backlog"}, id="turn-on-and-set-open"),
            pytest.param(0, "backlog", {"close_in": 1}, id="turn-on-with-open-stored"),
        ],
    )
    def test_refused(self, update, project, close_in, stored, data):
        response = update(close_in, stored, data)

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
        assert "default_state" in response.data
        assert (project.close_in, _group(project)) == (close_in, stored)

    @pytest.mark.parametrize(
        "close_in, stored, data, expected",
        [
            pytest.param(1, None, {"default_state": "cancelled"}, (1, "cancelled"), id="set-cancelled-while-on"),
            pytest.param(1, "cancelled", {"default_state": None}, (1, None), id="set-null-while-on"),
            pytest.param(0, None, {"close_in": 1}, (1, None), id="turn-on-with-null-stored"),
            pytest.param(0, "cancelled", {"close_in": 1}, (1, "cancelled"), id="turn-on-with-cancelled-stored"),
            pytest.param(
                0,
                "backlog",
                {"close_in": 1, "default_state": "cancelled"},
                (1, "cancelled"),
                id="turn-on-replacing-open",
            ),
            pytest.param(0, "backlog", {"close_in": 1, "default_state": None}, (1, None), id="turn-on-clearing-open"),
            pytest.param(0, None, {"default_state": "backlog"}, (0, "backlog"), id="set-open-while-off"),
            pytest.param(
                1, None, {"close_in": 0, "default_state": "backlog"}, (0, "backlog"), id="turn-off-and-set-open"
            ),
            # The settings page sends only the months; an open state stored earlier must not block that
            pytest.param(1, "backlog", {"close_in": 3}, (3, "backlog"), id="change-months-with-open-stored"),
        ],
    )
    def test_accepted(self, update, project, close_in, stored, data, expected):
        response = update(close_in, stored, data)

        assert response.status_code == status.HTTP_200_OK, response.data
        assert (project.close_in, _group(project)) == expected
