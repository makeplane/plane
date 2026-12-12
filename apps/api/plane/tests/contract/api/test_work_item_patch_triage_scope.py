# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""``PATCH /work-items/<pk>/`` does not reach intake work items that are still in triage.

They are reviewed through the intake endpoints, which apply the creator/admin rule.
"""

import pytest
from rest_framework import status

from plane.db.models import Intake, IntakeIssue, Issue, Project, ProjectMember, State, WorkspaceMember
from plane.tests.factories import UserFactory


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Intake Project", identifier="IP", workspace=workspace, intake_view=True)
    WorkspaceMember.objects.update_or_create(workspace=workspace, member=create_user, defaults={"role": 15})
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=15, is_active=True)
    return project


def _url(workspace, project, issue):
    return f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/work-items/{issue.id}/"


@pytest.mark.contract
@pytest.mark.usefixtures("mock_celery")
class TestWorkItemPatchTriageScope:
    @pytest.mark.django_db
    def test_member_cannot_patch_a_triage_work_item(self, api_key_client, workspace, project):
        intake = Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
        triage = State.objects.create(
            name="Triage", color="#000000", group="triage", is_triage=True, project=project, workspace=workspace
        )
        issue = Issue(name="Submitted", project=project, workspace=workspace, state=triage)
        issue.save(created_by_id=UserFactory().id)
        IntakeIssue.objects.create(intake=intake, issue=issue, project=project, workspace=workspace)

        response = api_key_client.patch(_url(workspace, project, issue), {"name": "Renamed"}, format="json")

        assert response.status_code == status.HTTP_404_NOT_FOUND, response.data
        issue.refresh_from_db()
        assert issue.name == "Submitted"

    @pytest.mark.django_db
    def test_member_can_still_patch_a_regular_work_item(self, api_key_client, workspace, project):
        state = State.objects.create(
            name="Todo", color="#000000", group="unstarted", project=project, workspace=workspace
        )
        issue = Issue(name="Regular", project=project, workspace=workspace, state=state)
        issue.save(created_by_id=UserFactory().id)

        response = api_key_client.patch(_url(workspace, project, issue), {"name": "Renamed"}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        issue.refresh_from_db()
        assert issue.name == "Renamed"
