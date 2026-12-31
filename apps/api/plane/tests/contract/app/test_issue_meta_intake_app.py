# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Contract tests for IssueMetaEndpoint with pending intake work items.

Email notification links open ``/<slug>/projects/<project_id>/issues/<issue_id>``,
which resolves through ``GET .../issues/<issue_id>/meta/`` and redirects to
``/<slug>/browse/<project_identifier>-<sequence_id>``. Pending intake items sit
in a triage state, so ``IssueMetaEndpoint`` must return their metadata while
enforcing the same restricted-guest visibility rule as issue detail and intake.
"""

from unittest import mock
from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import (
    Intake,
    IntakeIssue,
    Issue,
    Project,
    ProjectMember,
    State,
    StateGroup,
    User,
    WorkspaceMember,
)
from plane.db.models.intake import IntakeIssueStatus

META_URL = "/api/workspaces/{slug}/projects/{project_id}/issues/{issue_id}/meta/"
BROWSE_URL = "/api/workspaces/{slug}/work-items/{identifier}-{sequence_id}/"
INTAKE_DETAIL_URL = "/api/workspaces/{slug}/projects/{project_id}/inbox-issues/{issue_id}/"


def _make_user(prefix, workspace, project=None, role=None):
    user = User.objects.create(
        email=f"{prefix}-{uuid4().hex[:8]}@plane.so",
        username=f"{prefix}_{uuid4().hex[:8]}",
        first_name=prefix.title(),
    )
    user.set_password("test-password")
    user.save()
    if role is not None:
        WorkspaceMember.objects.create(workspace=workspace, member=user, role=role)
        if project is not None:
            ProjectMember.objects.create(project=project, member=user, workspace=workspace, role=role)
    return user


def _client_for(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _make_issue(name, project, workspace, author, state=None):
    issue = Issue(name=name, project=project, workspace=workspace, state=state)
    issue.save(created_by_id=author.id)
    return issue


def _make_pending_intake_issue(name, project, workspace, intake, triage_state, author):
    issue = _make_issue(name, project, workspace, author, state=triage_state)
    intake_issue = IntakeIssue(
        intake=intake,
        issue=issue,
        project=project,
        workspace=workspace,
        status=IntakeIssueStatus.PENDING,
    )
    intake_issue.save(created_by_id=author.id)
    return issue


def _meta_url(workspace, project, issue_id):
    return META_URL.format(slug=workspace.slug, project_id=project.id, issue_id=issue_id)


@pytest.fixture
def project(db, workspace, create_user):
    project = Project.objects.create(
        name="Intake Meta Project",
        identifier="IMP",
        workspace=workspace,
        created_by=create_user,
        intake_view=True,
        guest_view_all_features=False,
    )
    ProjectMember.objects.create(project=project, member=create_user, workspace=workspace, role=20)
    return project


@pytest.fixture
def triage_state(project, workspace):
    return State.objects.create(
        name="Triage",
        group=StateGroup.TRIAGE.value,
        project=project,
        workspace=workspace,
        color="#4E5355",
        sequence=65000,
    )


@pytest.fixture
def default_state(project, workspace):
    return State.objects.create(
        name="Backlog",
        group=StateGroup.BACKLOG.value,
        project=project,
        workspace=workspace,
        color="#A3A3A3",
        sequence=1000,
        default=True,
    )


@pytest.fixture
def intake(project, workspace):
    return Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)


@pytest.fixture
def member(workspace, project):
    return _make_user("member", workspace, project, role=15)


@pytest.fixture
def guest(workspace, project):
    return _make_user("guest", workspace, project, role=5)


@pytest.fixture
def outsider(workspace):
    return _make_user("outsider", workspace)


@pytest.mark.contract
@pytest.mark.django_db
class TestIssueMetaIntake:
    def test_member_resolves_pending_intake_and_browse_marks_is_intake(
        self, workspace, project, intake, triage_state, create_user, member
    ):
        issue = _make_pending_intake_issue(
            "Pending intake item", project, workspace, intake, triage_state, author=create_user
        )
        client = _client_for(member)

        meta = client.get(_meta_url(workspace, project, issue.id))
        assert meta.status_code == status.HTTP_200_OK, meta.data
        assert meta.data == {
            "sequence_id": issue.sequence_id,
            "project_identifier": project.identifier,
        }

        with mock.patch("plane.app.views.issue.base.recent_visited_task.delay"):
            browse = client.get(
                BROWSE_URL.format(
                    slug=workspace.slug,
                    identifier=meta.data["project_identifier"],
                    sequence_id=meta.data["sequence_id"],
                )
            )
        assert browse.status_code == status.HTTP_200_OK, browse.data
        assert str(browse.data["id"]) == str(issue.id)
        assert browse.data["is_intake"] is True

    def test_admin_resolves_pending_intake_issue(self, workspace, project, intake, triage_state, create_user):
        issue = _make_pending_intake_issue(
            "Admin pending intake", project, workspace, intake, triage_state, author=create_user
        )

        meta = _client_for(create_user).get(_meta_url(workspace, project, issue.id))
        assert meta.status_code == status.HTTP_200_OK, meta.data
        assert meta.data == {
            "sequence_id": issue.sequence_id,
            "project_identifier": project.identifier,
        }

    def test_unrestricted_guest_resolves_other_users_pending_intake_issue(
        self, workspace, project, intake, triage_state, create_user, guest
    ):
        project.guest_view_all_features = True
        project.save(update_fields=["guest_view_all_features"])
        issue = _make_pending_intake_issue(
            "Unrestricted guest intake", project, workspace, intake, triage_state, author=create_user
        )

        meta = _client_for(guest).get(_meta_url(workspace, project, issue.id))
        assert meta.status_code == status.HTTP_200_OK, meta.data
        assert meta.data == {
            "sequence_id": issue.sequence_id,
            "project_identifier": project.identifier,
        }

    def test_restricted_guest_resolves_own_pending_intake_issue(
        self, workspace, project, intake, triage_state, guest
    ):
        issue = _make_pending_intake_issue(
            "Guest own intake", project, workspace, intake, triage_state, author=guest
        )
        client = _client_for(guest)

        meta = client.get(_meta_url(workspace, project, issue.id))
        assert meta.status_code == status.HTTP_200_OK, meta.data
        assert meta.data == {
            "sequence_id": issue.sequence_id,
            "project_identifier": project.identifier,
        }

        with mock.patch("plane.app.views.issue.base.recent_visited_task.delay"):
            browse = client.get(
                BROWSE_URL.format(
                    slug=workspace.slug,
                    identifier=meta.data["project_identifier"],
                    sequence_id=meta.data["sequence_id"],
                )
            )
        assert browse.status_code == status.HTTP_200_OK, browse.data
        assert browse.data["is_intake"] is True

    def test_restricted_guest_blocked_from_other_users_pending_intake_issue(
        self, workspace, project, intake, triage_state, create_user, guest
    ):
        issue = _make_pending_intake_issue(
            "Hidden pending intake", project, workspace, intake, triage_state, author=create_user
        )
        client = _client_for(guest)

        meta = client.get(_meta_url(workspace, project, issue.id))
        assert meta.status_code == status.HTTP_403_FORBIDDEN, meta.data

        with mock.patch("plane.app.views.issue.base.recent_visited_task.delay"):
            browse = client.get(
                BROWSE_URL.format(
                    slug=workspace.slug,
                    identifier=project.identifier,
                    sequence_id=issue.sequence_id,
                )
            )
        assert browse.status_code == status.HTTP_403_FORBIDDEN, browse.data

        intake_detail = client.get(
            INTAKE_DETAIL_URL.format(slug=workspace.slug, project_id=project.id, issue_id=issue.id)
        )
        assert intake_detail.status_code == status.HTTP_403_FORBIDDEN, intake_detail.data

    def test_restricted_guest_blocked_from_other_users_regular_issue(
        self, workspace, project, default_state, create_user, guest
    ):
        issue = _make_issue("Regular issue", project, workspace, author=create_user, state=default_state)

        meta = _client_for(guest).get(_meta_url(workspace, project, issue.id))
        assert meta.status_code == status.HTTP_403_FORBIDDEN, meta.data

    def test_restricted_guest_blocked_from_nonexistent_issue(self, workspace, project, guest):
        meta = _client_for(guest).get(_meta_url(workspace, project, uuid4()))
        assert meta.status_code == status.HTTP_403_FORBIDDEN, meta.data

    def test_non_member_blocked_from_pending_intake_issue(
        self, workspace, project, intake, triage_state, create_user, outsider
    ):
        issue = _make_pending_intake_issue(
            "Outsider intake", project, workspace, intake, triage_state, author=create_user
        )

        meta = _client_for(outsider).get(_meta_url(workspace, project, issue.id))
        assert meta.status_code == status.HTTP_403_FORBIDDEN, meta.data

    def test_member_gets_404_for_deleted_pending_intake_issue(
        self, workspace, project, intake, triage_state, create_user, member
    ):
        issue = _make_pending_intake_issue(
            "Deleted intake", project, workspace, intake, triage_state, author=create_user
        )
        issue.deleted_at = timezone.now()
        issue.save(update_fields=["deleted_at"])

        meta = _client_for(member).get(_meta_url(workspace, project, issue.id))
        assert meta.status_code == status.HTTP_404_NOT_FOUND, meta.data

    def test_member_gets_404_for_pending_intake_issue_in_other_project(
        self, workspace, project, create_user, member
    ):
        other_project = Project.objects.create(
            name="Other Project", identifier="OTH", workspace=workspace, created_by=create_user, intake_view=True
        )
        other_triage = State.objects.create(
            name="Triage",
            group=StateGroup.TRIAGE.value,
            project=other_project,
            workspace=workspace,
            color="#4E5355",
            sequence=65000,
        )
        other_intake = Intake.objects.create(
            name="Intake", project=other_project, workspace=workspace, is_default=True
        )
        other_issue = _make_pending_intake_issue(
            "Other project intake", other_project, workspace, other_intake, other_triage, author=create_user
        )

        meta = _client_for(member).get(_meta_url(workspace, project, other_issue.id))
        assert meta.status_code == status.HTTP_404_NOT_FOUND, meta.data

    def test_member_resolves_regular_issue(self, workspace, project, default_state, create_user, member):
        issue = _make_issue("Regular issue", project, workspace, author=create_user, state=default_state)

        meta = _client_for(member).get(_meta_url(workspace, project, issue.id))
        assert meta.status_code == status.HTTP_200_OK, meta.data
        assert meta.data == {
            "sequence_id": issue.sequence_id,
            "project_identifier": project.identifier,
        }
