# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Writing to the intake of a project that doesn't have intake enabled.

POST   /api/v1/workspaces/<slug>/projects/<project_id>/intake-issues/
PATCH  /api/v1/workspaces/<slug>/projects/<project_id>/intake-issues/<issue_id>/
DELETE /api/v1/workspaces/<slug>/projects/<project_id>/intake-issues/<issue_id>/

The views refused the call only when intake was switched off *and* the project had
no intake. After switching intake off, POST still answered 201 for a work item that
GET doesn't return, and a project without an intake got a 500 from all three.
"""

from uuid import uuid4

import pytest
from rest_framework import status

from plane.db.models import Intake, IntakeIssue, Issue, Project, ProjectMember


def _project(workspace, user, intake_view):
    project = Project.objects.create(
        name="Intake Project", identifier="IP", workspace=workspace, created_by=user, intake_view=intake_view
    )
    ProjectMember.objects.create(project=project, member=user, role=20, is_active=True)
    return project


@pytest.fixture
def switched_off(db, workspace, create_user):
    """A project that used intake and then switched it off."""
    project = _project(workspace, create_user, intake_view=False)
    Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
    return project


@pytest.fixture
def without_intake(db, workspace, create_user):
    """A project that has the setting on, but no intake."""
    return _project(workspace, create_user, intake_view=True)


def _url(project, issue_id=None):
    url = f"/api/v1/workspaces/{project.workspace.slug}/projects/{project.id}/intake-issues/"
    return f"{url}{issue_id}/" if issue_id else url


def _assert_refused(response):
    assert response.status_code == status.HTTP_400_BAD_REQUEST, response.data
    assert response.data["error"].startswith("Intake is not enabled for this project")


@pytest.mark.contract
@pytest.mark.django_db
@pytest.mark.usefixtures("mock_celery")
class TestIntakeNotEnabled:
    @pytest.mark.parametrize("project_fixture", ["switched_off", "without_intake"])
    def test_create_is_refused(self, request, api_key_client, project_fixture):
        project = request.getfixturevalue(project_fixture)

        response = api_key_client.post(_url(project), {"issue": {"name": "Request"}}, format="json")

        _assert_refused(response)
        assert not Issue.objects.filter(project=project).exists()

    def test_update_and_delete_are_refused_when_switched_off(self, api_key_client, switched_off):
        issue = Issue.objects.create(name="Request", project=switched_off, workspace=switched_off.workspace)
        IntakeIssue.objects.create(
            intake=Intake.objects.get(project=switched_off),
            issue=issue,
            project=switched_off,
            workspace=switched_off.workspace,
        )

        _assert_refused(api_key_client.patch(_url(switched_off, issue.id), {"issue": {"name": "New"}}, format="json"))
        _assert_refused(api_key_client.delete(_url(switched_off, issue.id)))

        issue.refresh_from_db()
        assert issue.name == "Request"
        assert IntakeIssue.objects.filter(issue=issue).exists()

    def test_update_and_delete_are_refused_without_an_intake(self, api_key_client, without_intake):
        url = _url(without_intake, uuid4())

        _assert_refused(api_key_client.patch(url, {"issue": {"name": "New"}}, format="json"))
        _assert_refused(api_key_client.delete(url))
