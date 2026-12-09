# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A work item's state and parent are written only through ``state_id`` and ``parent_id``.

``IssueCreateSerializer`` uses ``fields = "__all__"``, so the raw ``state`` relation used to be
writable too and won over the ``state_id`` alias. A guest posting ``{"state": null}`` to intake
undid the triage state the view forces, and the work item landed in the project's default state,
in the normal list, instead of triage.
"""

from uuid import uuid4

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.celery import app as celery_app
from plane.db.models import Intake, Issue, Project, ProjectMember, State, User, WorkspaceMember


@pytest.fixture(autouse=True)
def celery_eager():
    """Run background tasks in-process; there is no broker in the test stack."""
    original = (celery_app.conf.task_always_eager, celery_app.conf.task_eager_propagates)
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = False
    yield
    celery_app.conf.task_always_eager, celery_app.conf.task_eager_propagates = original


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Intake", identifier="INT", workspace=workspace, intake_view=True)
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
    return project


@pytest.fixture
def todo(project):
    return State.objects.create(
        name="Todo", group="unstarted", default=True, project=project, workspace=project.workspace
    )


@pytest.fixture
def guest_client(project):
    unique = uuid4().hex[:8]
    guest = User.objects.create(email=f"guest-{unique}@plane.so", username=f"guest_{unique}")
    WorkspaceMember.objects.create(workspace=project.workspace, member=guest, role=5)
    ProjectMember.objects.create(project=project, member=guest, workspace=project.workspace, role=5)
    client = APIClient()
    client.force_authenticate(user=guest)
    return client


@pytest.mark.contract
@pytest.mark.django_db
class TestIssueCreateRawState:
    def test_guest_intake_with_null_state_stays_in_triage(self, guest_client, project, todo):
        response = guest_client.post(
            f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/intake-issues/",
            {"issue": {"name": "From a guest", "state": None}},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK, response.data
        issue = Issue.all_objects.get(name="From a guest")
        assert issue.state.group == "triage"
        assert issue.state_id != todo.id

    def test_raw_state_does_not_override_state_id(self, session_client, project, todo):
        done = State.objects.create(name="Done", group="completed", project=project, workspace=project.workspace)

        response = session_client.post(
            f"/api/workspaces/{project.workspace.slug}/projects/{project.id}/issues/",
            {"name": "Member item", "state_id": str(done.id), "state": str(todo.id)},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        assert Issue.objects.get(name="Member item").state_id == done.id
