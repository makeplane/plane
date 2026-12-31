# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The work item PATCH and PUT find the work item the way the GET does.

Intake items still in triage, drafts and archived items are not edited through them: triage items are reviewed
through the intake endpoints, and drafts and archived items stay out of the generic work item update.
"""

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIRequestFactory

from plane.api.views import IssueDetailAPIEndpoint
from plane.db.models import Intake, IntakeIssue, Issue, Project, ProjectMember, State, WorkspaceMember
from plane.tests.factories import UserFactory

HIDDEN_KINDS = ["triage", "draft", "archived"]


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(name="Intake Project", identifier="IP", workspace=workspace, intake_view=True)
    WorkspaceMember.objects.update_or_create(workspace=workspace, member=create_user, defaults={"role": 15})
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=15, is_active=True)
    return project


def _work_item(workspace, project, kind="regular", **fields):
    group = {"triage": "triage", "archived": "completed"}.get(kind, "unstarted")
    state = State.objects.create(
        name=kind, color="#000000", group=group, is_triage=kind == "triage", project=project, workspace=workspace
    )
    issue = Issue(
        name="Original",
        project=project,
        workspace=workspace,
        state=state,
        is_draft=kind == "draft",
        archived_at=timezone.now().date() if kind == "archived" else None,
        **fields,
    )
    issue.save(created_by_id=UserFactory().id)
    if kind == "triage":
        intake = Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
        IntakeIssue.objects.create(intake=intake, issue=issue, project=project, workspace=workspace)
    return issue


def _url(workspace, project, issue):
    return f"/api/v1/workspaces/{workspace.slug}/projects/{project.id}/work-items/{issue.id}/"


def _put(api_token, workspace, project, data):
    # The PUT handler is not mounted on a URL in this repo, so the view is called directly
    request = APIRequestFactory().put("/", data, format="json", HTTP_X_API_KEY=api_token.token)
    return IssueDetailAPIEndpoint.as_view()(request, slug=workspace.slug, project_id=project.id)


def _with_external_id(external_id):
    # Plain manager on purpose: it also counts triage, draft and archived items
    return Issue.objects.filter(external_id=external_id, external_source="github")


@pytest.mark.contract
@pytest.mark.usefixtures("mock_celery")
class TestWorkItemPatchScope:
    @pytest.mark.django_db
    @pytest.mark.parametrize("kind", HIDDEN_KINDS)
    def test_member_cannot_patch_a_hidden_work_item(self, api_key_client, workspace, project, kind):
        issue = _work_item(workspace, project, kind)

        response = api_key_client.patch(_url(workspace, project, issue), {"name": "Renamed"}, format="json")

        assert response.status_code == status.HTTP_404_NOT_FOUND, response.data
        issue.refresh_from_db()
        assert issue.name == "Original"

    @pytest.mark.django_db
    def test_member_cannot_patch_a_work_item_in_an_archived_project(self, api_key_client, workspace, project):
        issue = _work_item(workspace, project)
        project.archived_at = timezone.now()
        project.save(update_fields=["archived_at"])

        response = api_key_client.patch(_url(workspace, project, issue), {"name": "Renamed"}, format="json")

        assert response.status_code == status.HTTP_404_NOT_FOUND, response.data
        issue.refresh_from_db()
        assert issue.name == "Original"

    @pytest.mark.django_db
    def test_member_can_still_patch_a_regular_work_item(self, api_key_client, workspace, project):
        issue = _work_item(workspace, project)

        response = api_key_client.patch(_url(workspace, project, issue), {"name": "Renamed"}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        issue.refresh_from_db()
        assert issue.name == "Renamed"


@pytest.mark.contract
@pytest.mark.usefixtures("mock_celery")
class TestWorkItemPutScope:
    @pytest.mark.django_db
    @pytest.mark.parametrize("kind", HIDDEN_KINDS)
    def test_put_neither_updates_nor_duplicates_a_hidden_work_item(self, api_token, workspace, project, kind):
        issue = _work_item(workspace, project, kind, external_id="ext-1", external_source="github")

        response = _put(
            api_token, workspace, project, {"name": "Renamed", "external_id": "ext-1", "external_source": "github"}
        )

        assert response.status_code == status.HTTP_409_CONFLICT, response.data
        assert response.data == {
            "error": "Issue with the same external id and external source already exists",
            "id": str(issue.id),
        }
        issue.refresh_from_db()
        assert issue.name == "Original"
        assert list(_with_external_id("ext-1")) == [issue]

    @pytest.mark.django_db
    def test_put_still_updates_a_regular_work_item(self, api_token, workspace, project):
        issue = _work_item(workspace, project, external_id="ext-1", external_source="github")

        response = _put(
            api_token, workspace, project, {"name": "Renamed", "external_id": "ext-1", "external_source": "github"}
        )

        assert response.status_code == status.HTTP_200_OK, response.data
        issue.refresh_from_db()
        assert issue.name == "Renamed"
        assert list(_with_external_id("ext-1")) == [issue]

    @pytest.mark.django_db
    def test_put_updates_the_regular_item_when_an_archived_one_shares_its_external_id(
        self, api_token, workspace, project
    ):
        archived = _work_item(workspace, project, "archived", external_id="ext-1", external_source="github")
        regular = _work_item(workspace, project, external_id="ext-1", external_source="github")

        response = _put(
            api_token, workspace, project, {"name": "Renamed", "external_id": "ext-1", "external_source": "github"}
        )

        assert response.status_code == status.HTTP_200_OK, response.data
        archived.refresh_from_db()
        regular.refresh_from_db()
        assert (archived.name, regular.name) == ("Original", "Renamed")

    @pytest.mark.django_db
    def test_put_still_creates_a_new_work_item(self, api_token, workspace, project):
        response = _put(
            api_token, workspace, project, {"name": "Created", "external_id": "ext-2", "external_source": "github"}
        )

        assert response.status_code == status.HTTP_201_CREATED, response.data
        created = _with_external_id("ext-2").get()
        assert str(created.id) == str(response.data["id"])
        assert created.name == "Created"
