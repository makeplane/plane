# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Declining an intake work item emails the requester once."""

from unittest import mock

import pytest
from rest_framework import status

from plane.bgtasks.intake_notification_task import send_intake_declined_email
from plane.celery import app as celery_app
from plane.db.models import Intake, IntakeIssue, Issue, Project, ProjectMember, State, User


@pytest.fixture(autouse=True)
def celery_eager():
    """Run the issue activity task in-process; there is no broker in the test stack."""
    original_always_eager = celery_app.conf.task_always_eager
    original_eager_propagates = celery_app.conf.task_eager_propagates
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = False
    yield
    celery_app.conf.task_always_eager = original_always_eager
    celery_app.conf.task_eager_propagates = original_eager_propagates


@pytest.fixture
def requester(db):
    return User.objects.create(
        email="requester@plane.so",
        username="requester",
        first_name="Request",
        last_name="Er",
    )


@pytest.fixture
def intake_issue(db, workspace, create_user, requester):
    project = Project.objects.create(
        name="Intake Project", identifier="IP", workspace=workspace, created_by=create_user, intake_view=True
    )
    ProjectMember.objects.create(project=project, member=create_user, role=20, is_active=True)
    State.objects.create(
        name="Backlog",
        color="#000000",
        group="backlog",
        default=True,
        project=project,
        workspace=workspace,
    )
    intake = Intake.objects.create(name="Intake", project=project, workspace=workspace, is_default=True)
    issue = Issue.objects.create(name="Intake Issue", project=project, workspace=workspace)
    intake_issue = IntakeIssue.objects.create(
        intake=intake,
        issue=issue,
        project=project,
        workspace=workspace,
    )
    IntakeIssue.objects.filter(pk=intake_issue.pk).update(created_by=requester)
    intake_issue.refresh_from_db()
    return intake_issue


def _app_url(intake_issue):
    return (
        f"/api/workspaces/{intake_issue.workspace.slug}/projects/{intake_issue.project_id}"
        f"/intake-issues/{intake_issue.issue_id}/"
    )


def _api_url(intake_issue):
    return (
        f"/api/v1/workspaces/{intake_issue.workspace.slug}/projects/{intake_issue.project_id}"
        f"/intake-issues/{intake_issue.issue_id}/"
    )


@pytest.mark.contract
@pytest.mark.django_db
class TestIntakeDeclinedEmailContract:
    def test_app_decline_emails_requester(self, session_client, intake_issue, create_user):
        with (
            mock.patch("plane.app.views.intake.base.send_intake_declined_email") as email_task,
            mock.patch("plane.app.views.intake.base.issue_activity"),
            mock.patch("plane.app.views.intake.base.base_host", return_value="https://plane.example.com"),
        ):
            response = session_client.patch(_app_url(intake_issue), {"status": -1}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        intake_issue.refresh_from_db()
        assert intake_issue.status == -1
        email_task.delay.assert_called_once_with(
            intake_issue_id=str(intake_issue.id),
            actor_id=str(create_user.id),
            current_site="https://plane.example.com",
        )

    def test_api_decline_emails_requester(self, api_key_client, intake_issue, create_user):
        with (
            mock.patch("plane.api.views.intake.send_intake_declined_email") as email_task,
            mock.patch("plane.api.views.intake.issue_activity"),
            mock.patch("plane.api.views.intake.base_host", return_value="https://plane.example.com"),
        ):
            response = api_key_client.patch(_api_url(intake_issue), {"status": -1}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        intake_issue.refresh_from_db()
        assert intake_issue.status == -1
        email_task.delay.assert_called_once_with(
            intake_issue_id=str(intake_issue.id),
            actor_id=str(create_user.id),
            current_site="https://plane.example.com",
        )

    def test_decline_only_emails_once(self, session_client, intake_issue, create_user):
        with (
            mock.patch("plane.app.views.intake.base.send_intake_declined_email") as email_task,
            mock.patch("plane.app.views.intake.base.issue_activity"),
            mock.patch("plane.app.views.intake.base.base_host", return_value="https://plane.example.com"),
        ):
            session_client.patch(_app_url(intake_issue), {"status": -1}, format="json")
            response = session_client.patch(_app_url(intake_issue), {"status": -1}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        email_task.delay.assert_called_once()

    def test_other_status_changes_do_not_send_declined_email(self, session_client, intake_issue, create_user):
        with (
            mock.patch("plane.app.views.intake.base.send_intake_declined_email") as email_task,
            mock.patch("plane.app.views.intake.base.issue_activity"),
            mock.patch("plane.app.views.intake.base.base_host", return_value="https://plane.example.com"),
        ):
            response = session_client.patch(_app_url(intake_issue), {"status": 1}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        email_task.delay.assert_not_called()


@pytest.mark.unit
@pytest.mark.django_db
class TestIntakeDeclinedEmailTask:
    def test_sends_email_to_requester(self, intake_issue, create_user):
        with (
            mock.patch(
                "plane.bgtasks.intake_notification_task.get_email_configuration",
                return_value=("smtp.example.com", "user", "pass", "587", "1", "0", "Plane <no-reply@example.com>"),
            ),
            mock.patch(
                "plane.bgtasks.intake_notification_task.render_to_string", return_value="<p>Declined</p>"
            ) as render,
            mock.patch("plane.bgtasks.intake_notification_task.get_connection"),
            mock.patch("plane.bgtasks.intake_notification_task.EmailMultiAlternatives") as message_cls,
        ):
            send_intake_declined_email(
                intake_issue_id=str(intake_issue.id),
                actor_id=str(create_user.id),
                current_site="https://plane.example.com",
            )

        message_cls.assert_called_once()
        assert message_cls.call_args.kwargs["to"] == ["requester@plane.so"]
        assert "IP-" in message_cls.call_args.kwargs["subject"]
        message_cls.return_value.send.assert_called_once()
        context = render.call_args.args[1]
        assert context["issue_identifier"].startswith("IP-")
        assert context["intake_url"].startswith(
            f"https://plane.example.com/{intake_issue.workspace.slug}/projects/{intake_issue.project_id}/intake/"
        )

    def test_skips_email_when_requester_declines_own_request(self, intake_issue, requester):
        with (
            mock.patch(
                "plane.bgtasks.intake_notification_task.get_email_configuration",
                return_value=("smtp.example.com", "user", "pass", "587", "1", "0", "Plane <no-reply@example.com>"),
            ),
            mock.patch("plane.bgtasks.intake_notification_task.EmailMultiAlternatives") as message_cls,
        ):
            send_intake_declined_email(
                intake_issue_id=str(intake_issue.id),
                actor_id=str(requester.id),
                current_site="https://plane.example.com",
            )

        message_cls.assert_not_called()
