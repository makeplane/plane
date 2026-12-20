# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging

# Third party imports
from celery import shared_task
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string

# Module imports
from plane.db.models import IntakeIssue, User
from plane.license.utils.instance_value import get_email_configuration
from plane.utils.email import generate_plain_text_from_html
from plane.utils.exception_logger import log_exception


@shared_task
def send_intake_declined_email(intake_issue_id, actor_id, current_site):
    """Notify the requester when their intake work item is declined."""
    try:
        intake_issue = IntakeIssue.objects.select_related(
            "issue",
            "issue__project",
            "issue__project__workspace",
            "created_by",
        ).get(pk=intake_issue_id)

        receiver = intake_issue.created_by
        receiver_email = None
        receiver_name = ""

        # Do not email the person who declined the request, and fall back to the
        # original source email for intake items submitted without a Plane user.
        if receiver and receiver.email and str(receiver.id) != str(actor_id):
            receiver_email = receiver.email
            receiver_name = receiver.display_name
        elif intake_issue.source_email:
            receiver_email = intake_issue.source_email

        if not receiver_email:
            return

        issue = intake_issue.issue
        project = issue.project
        workspace = project.workspace
        actor = User.objects.filter(pk=actor_id).first()
        actor_name = actor.display_name if actor else "A project admin"
        issue_identifier = f"{project.identifier}-{issue.sequence_id}"
        intake_url = (
            f"{current_site}/{workspace.slug}/projects/{project.id}/intake/?currentTab=open&inboxIssueId={issue.id}"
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
        text_content = generate_plain_text_from_html(html_content)

        connection = get_connection(
            host=EMAIL_HOST,
            port=int(EMAIL_PORT),
            username=EMAIL_HOST_USER,
            password=EMAIL_HOST_PASSWORD,
            use_tls=EMAIL_USE_TLS == "1",
            use_ssl=EMAIL_USE_SSL == "1",
        )

        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=EMAIL_FROM,
            to=[receiver_email],
            connection=connection,
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send()
        logging.getLogger("plane.worker").info("Intake declined email sent successfully.")
    except Exception as e:
        log_exception(e)
