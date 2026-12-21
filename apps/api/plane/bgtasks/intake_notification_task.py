# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging
import smtplib

# Third party imports
from celery import shared_task
from celery.exceptions import Retry
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string

# Module imports
from plane.db.models import IntakeIssue, User
from plane.db.models.intake import IntakeIssueStatus
from plane.license.utils.instance_value import get_email_configuration
from plane.utils.email import generate_plain_text_from_html
from plane.utils.exception_logger import log_exception


MAX_SEND_RETRIES = 3
SMTP_TIMEOUT_SECONDS = 30


def _is_transient_send_error(exc):
    """True for delivery failures that may succeed on a later attempt."""
    if isinstance(exc, smtplib.SMTPServerDisconnected):
        return True
    if isinstance(exc, smtplib.SMTPResponseException):
        # 4xx replies are temporary; 5xx replies are permanent.
        return 400 <= exc.smtp_code < 500
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        # Greylisting refuses the recipient with a 4xx reply.
        return all(400 <= code < 500 for code, _ in exc.recipients.values())
    if isinstance(exc, smtplib.SMTPException):
        return False
    # Connection refused/reset, timeouts and DNS failures.
    return isinstance(exc, OSError)


@shared_task(bind=True, max_retries=MAX_SEND_RETRIES)
def send_intake_declined_email(self, intake_issue_id, actor_id, current_site):
    """Notify the requester when their intake work item is declined."""
    try:
        intake_issue = IntakeIssue.objects.select_related(
            "issue",
            "issue__project",
            "issue__project__workspace",
            "created_by",
        ).get(pk=intake_issue_id)

        # The request may have been accepted or snoozed again before this ran.
        if intake_issue.status != IntakeIssueStatus.REJECTED:
            return

        actor = User.objects.filter(pk=actor_id).first()
        receiver = intake_issue.created_by
        receiver_email = None
        receiver_name = ""

        if receiver:
            # Do not email the person who declined their own request.
            if str(receiver.id) == str(actor_id):
                return
            receiver_email = receiver.email
            receiver_name = receiver.display_name
        else:
            # Intake items submitted without a Plane user keep the source email.
            receiver_email = (intake_issue.source_email or "").strip()
            if actor and actor.email and receiver_email.lower() == actor.email.lower():
                return

        if not receiver_email:
            return

        issue = intake_issue.issue
        project = issue.project
        workspace = project.workspace
        actor_name = actor.display_name if actor else "A project admin"
        issue_identifier = f"{project.identifier}-{issue.sequence_id}"
        intake_url = (
            f"{current_site}/{workspace.slug}/projects/{project.id}/intake/?currentTab=closed&inboxIssueId={issue.id}"
        )

        context = {
            "issue_name": issue.name,
            "issue_identifier": issue_identifier,
            "project_name": project.name,
            "workspace_name": workspace.name,
            "actor_name": actor_name,
            "receiver_name": receiver_name,
            "intake_url": intake_url,
        }

        (
            EMAIL_HOST,
            EMAIL_HOST_USER,
            EMAIL_HOST_PASSWORD,
            EMAIL_PORT,
            EMAIL_USE_TLS,
            EMAIL_USE_SSL,
            EMAIL_FROM,
        ) = get_email_configuration()

        subject = f"Your intake request {issue_identifier} was declined"
        html_content = render_to_string("emails/notifications/intake-declined.html", context)
        # The HTML only carries the link in an href, which the plain-text conversion drops.
        text_content = f"{generate_plain_text_from_html(html_content)}\n\nView intake request: {intake_url}\n"

        connection = get_connection(
            host=EMAIL_HOST,
            port=int(EMAIL_PORT),
            username=EMAIL_HOST_USER,
            password=EMAIL_HOST_PASSWORD,
            use_tls=EMAIL_USE_TLS == "1",
            use_ssl=EMAIL_USE_SSL == "1",
            timeout=SMTP_TIMEOUT_SECONDS,
        )

        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=EMAIL_FROM,
            to=[receiver_email],
            connection=connection,
        )
        msg.attach_alternative(html_content, "text/html")
        try:
            # Open explicitly so send() leaves the connection open: a failed close must
            # not look like a failed send and resend an accepted message.
            connection.open()
            msg.send()
        except Exception as e:
            if _is_transient_send_error(e) and self.request.retries < MAX_SEND_RETRIES:
                raise self.retry(exc=e, countdown=60 * 2**self.request.retries)
            raise
        finally:
            try:
                connection.close()
            except Exception as e:
                log_exception(e)
        logging.getLogger("plane.worker").info("Intake declined email sent successfully.")
    except Retry:
        raise
    except Exception as e:
        log_exception(e)
