# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Declining an intake work item emails the requester once."""

import smtplib
from unittest import mock

import pytest
from django.db import transaction
from rest_framework import status

from plane.bgtasks.intake_notification_task import send_intake_declined_email
from celery.exceptions import Retry

from plane.celery import app as celery_app
from plane.db.models import Intake, IntakeIssue, Issue, Project, ProjectMember, State, User
from plane.db.models.intake import IntakeIssueStatus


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

    @pytest.mark.parametrize("surface", ["app", "api"])
    def test_stale_read_does_not_restore_a_reopened_decline(
        self, surface, session_client, api_key_client, intake_issue
    ):
        """Another request reopens the item after this one read it as declined."""
        IntakeIssue.objects.filter(pk=intake_issue.pk).update(status=IntakeIssueStatus.REJECTED)
        module, client, url = {
            "app": ("plane.app.views.intake.base", session_client, _app_url(intake_issue)),
            "api": ("plane.api.views.intake", api_key_client, _api_url(intake_issue)),
        }[surface]
        real_atomic = transaction.atomic

        def reopen_then_atomic():
            IntakeIssue.objects.filter(pk=intake_issue.pk).update(status=IntakeIssueStatus.PENDING)
            return real_atomic()

        with (
            mock.patch(f"{module}.send_intake_declined_email") as email_task,
            mock.patch(f"{module}.issue_activity"),
            mock.patch(f"{module}.base_host", return_value="https://plane.example.com"),
            mock.patch(f"{module}.transaction", mock.Mock(atomic=reopen_then_atomic)),
        ):
            response = client.patch(url, {"source": "FORMS"}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        intake_issue.refresh_from_db()
        assert intake_issue.status == IntakeIssueStatus.PENDING
        assert intake_issue.source == "FORMS"
        email_task.delay.assert_not_called()

    def test_other_status_changes_do_not_send_declined_email(self, session_client, intake_issue, create_user):
        with (
            mock.patch("plane.app.views.intake.base.send_intake_declined_email") as email_task,
            mock.patch("plane.app.views.intake.base.issue_activity"),
            mock.patch("plane.app.views.intake.base.base_host", return_value="https://plane.example.com"),
        ):
            response = session_client.patch(_app_url(intake_issue), {"status": 1}, format="json")

        assert response.status_code == status.HTTP_200_OK, response.data
        email_task.delay.assert_not_called()


EMAIL_CONFIGURATION = ("smtp.example.com", "user", "pass", "587", "1", "0", "Plane <no-reply@example.com>")


@pytest.fixture
def declined_intake_issue(intake_issue):
    IntakeIssue.objects.filter(pk=intake_issue.pk).update(status=IntakeIssueStatus.REJECTED)
    intake_issue.refresh_from_db()
    return intake_issue


def _run_task(intake_issue, actor_id):
    send_intake_declined_email(
        intake_issue_id=str(intake_issue.id),
        actor_id=str(actor_id),
        current_site="https://plane.example.com",
    )


@pytest.fixture
def mail():
    with (
        mock.patch(
            "plane.bgtasks.intake_notification_task.get_email_configuration",
            return_value=EMAIL_CONFIGURATION,
        ),
        mock.patch("plane.bgtasks.intake_notification_task.render_to_string", return_value="<p>Declined</p>") as render,
        mock.patch("plane.bgtasks.intake_notification_task.get_connection") as get_connection,
        mock.patch("plane.bgtasks.intake_notification_task.EmailMultiAlternatives") as message_cls,
    ):
        yield mock.Mock(
            render=render,
            message_cls=message_cls,
            get_connection=get_connection,
            connection=get_connection.return_value,
        )


@pytest.mark.unit
@pytest.mark.django_db
class TestIntakeDeclinedEmailTask:
    def test_sends_email_to_requester(self, declined_intake_issue, create_user, mail):
        _run_task(declined_intake_issue, create_user.id)

        mail.message_cls.assert_called_once()
        kwargs = mail.message_cls.call_args.kwargs
        assert kwargs["to"] == ["requester@plane.so"]
        assert "IP-" in kwargs["subject"]
        mail.message_cls.return_value.send.assert_called_once()
        context = mail.render.call_args.args[1]
        assert context["issue_identifier"].startswith("IP-")
        expected_url = (
            f"https://plane.example.com/{declined_intake_issue.workspace.slug}/projects/"
            f"{declined_intake_issue.project_id}/intake/?currentTab=closed&inboxIssueId={declined_intake_issue.issue_id}"
        )
        assert context["intake_url"] == expected_url
        assert expected_url in kwargs["body"]
        assert mail.get_connection.call_args.kwargs["timeout"] > 0

    def test_skips_email_when_requester_declines_own_request(self, declined_intake_issue, requester, mail):
        _run_task(declined_intake_issue, requester.id)

        mail.message_cls.assert_not_called()

    def test_self_decline_does_not_fall_back_to_source_email(self, declined_intake_issue, requester, mail):
        IntakeIssue.objects.filter(pk=declined_intake_issue.pk).update(source_email="someone@example.com")

        _run_task(declined_intake_issue, requester.id)

        mail.message_cls.assert_not_called()

    def test_uses_source_email_when_there_is_no_requester(self, declined_intake_issue, create_user, mail):
        IntakeIssue.objects.filter(pk=declined_intake_issue.pk).update(
            created_by=None, source_email="someone@example.com"
        )

        _run_task(declined_intake_issue, create_user.id)

        assert mail.message_cls.call_args.kwargs["to"] == ["someone@example.com"]

    def test_skips_email_when_source_email_is_the_actor(self, declined_intake_issue, create_user, mail):
        IntakeIssue.objects.filter(pk=declined_intake_issue.pk).update(
            created_by=None, source_email=f" {create_user.email.upper()} "
        )

        _run_task(declined_intake_issue, create_user.id)

        mail.message_cls.assert_not_called()

    def test_does_not_retry_when_only_closing_the_connection_fails(self, declined_intake_issue, create_user, mail):
        mail.connection.close.side_effect = TimeoutError("QUIT timed out")

        with (
            mock.patch.object(send_intake_declined_email, "retry") as retry,
            mock.patch("plane.bgtasks.intake_notification_task.log_exception"),
        ):
            _run_task(declined_intake_issue, create_user.id)

        mail.connection.open.assert_called_once()
        mail.message_cls.return_value.send.assert_called_once()
        retry.assert_not_called()

    def test_skips_email_when_request_is_no_longer_declined(self, intake_issue, create_user, mail):
        IntakeIssue.objects.filter(pk=intake_issue.pk).update(status=IntakeIssueStatus.ACCEPTED)

        _run_task(intake_issue, create_user.id)

        mail.message_cls.assert_not_called()

    @pytest.mark.parametrize(
        "error",
        [
            smtplib.SMTPServerDisconnected("connection lost"),
            smtplib.SMTPConnectError(421, b"try again later"),
            smtplib.SMTPRecipientsRefused({"requester@plane.so": (450, b"greylisted")}),
            TimeoutError("timed out"),
        ],
    )
    def test_retries_transient_delivery_failure(self, declined_intake_issue, create_user, mail, error):
        mail.message_cls.return_value.send.side_effect = error

        with mock.patch.object(send_intake_declined_email, "retry", side_effect=Retry()) as retry:
            with pytest.raises(Retry):
                _run_task(declined_intake_issue, create_user.id)

        assert retry.call_args.kwargs["exc"] is error

    @pytest.mark.parametrize(
        "error",
        [
            smtplib.SMTPConnectError(554, b"no service"),
            smtplib.SMTPDataError(550, b"mailbox unavailable"),
            smtplib.SMTPRecipientsRefused({"requester@plane.so": (550, b"no such user")}),
        ],
    )
    def test_does_not_retry_permanent_delivery_failure(self, declined_intake_issue, create_user, mail, error):
        mail.message_cls.return_value.send.side_effect = error

        with (
            mock.patch.object(send_intake_declined_email, "retry") as retry,
            mock.patch("plane.bgtasks.intake_notification_task.log_exception") as log_exception,
        ):
            _run_task(declined_intake_issue, create_user.id)

        retry.assert_not_called()
        log_exception.assert_called_once()
