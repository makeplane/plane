# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from rest_framework import status

from plane.db.models import Intake, IntakeIssue, Issue, Project, ProjectMember, State


@pytest.fixture
def intake_setup(db, workspace, create_user):
    project = Project.objects.create(
        name="Intake Delete Project",
        identifier="IDP",
        workspace=workspace,
        created_by=create_user,
        intake_view=True,
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(
        name="Triage",
        color="#000000",
        group="triage",
        default=True,
        project=project,
        workspace=workspace,
        created_by=create_user,
    )
    intake = Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
    issue = Issue.objects.create(
        name="Orphaned Intake Issue", project=project, workspace=workspace, created_by=create_user
    )
    intake_issue = IntakeIssue.objects.create(
        intake=intake, issue=issue, project=project, workspace=workspace, status=-2
    )
    return project, issue, intake_issue


@pytest.mark.contract
@pytest.mark.django_db
class TestIntakeIssueDeleteMissingLinkedIssue:
    def test_api_delete_succeeds_when_linked_issue_already_deleted(self, api_key_client, workspace, intake_setup):
        project, issue, intake_issue = intake_setup
        issue.delete()

        url = f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/intake-issues/{issue.id}/"
        response = api_key_client.delete(url)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not IntakeIssue.objects.filter(pk=intake_issue.pk).exists()

    def test_app_delete_succeeds_when_linked_issue_already_deleted(self, session_client, workspace, intake_setup):
        project, issue, intake_issue = intake_setup
        issue.delete()

        url = f"/api/workspaces/{workspace.slug}/projects/{project.id}/intake-issues/{issue.id}/"
        response = session_client.delete(url)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not IntakeIssue.objects.filter(pk=intake_issue.pk).exists()
