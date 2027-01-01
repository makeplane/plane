# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging

# Third party imports
from celery import shared_task

# Django imports
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string

# Module imports
from plane.authentication.utils.email_change import is_code_live, is_current_address_code_live
from plane.license.utils.instance_value import get_email_configuration
from plane.utils.email import generate_plain_text_from_html, open_mail_connection, retry_or_log_email_error


# Codes expire in 10 minutes, so this retries sooner than the other emails
@shared_task(bind=True, max_retries=4)
def send_email_update_magic_code(self, email, token, new_email=None, code_key=None):
    """
    Send a code that confirms an email change.

    Args:
        email: The address the code is sent to
        token: The code
        new_email: The address the account would move to; only given when the code goes to the current address
        code_key: The cache key of the code; only given when the code goes to the new address
    """
    try:
        (
            EMAIL_HOST,
            EMAIL_HOST_USER,
            EMAIL_HOST_PASSWORD,
            EMAIL_PORT,
            EMAIL_USE_TLS,
            EMAIL_USE_SSL,
            EMAIL_FROM,
        ) = get_email_configuration()

        # Send the mail
        subject = "Confirm your email address change" if new_email else "Verify your new email address"
        template = "emails/user/email_change_code.html" if new_email else "emails/auth/magic_signin.html"
        context = {"code": token, "email": email, "new_email": new_email}

        html_content = render_to_string(template, context)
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
            to=[email],
            connection=connection,
        )
        msg.attach_alternative(html_content, "text/html")
        with open_mail_connection(connection):
            # A retry can come after the code expired or a newer request replaced it
            if new_email and not is_current_address_code_live(email, new_email, token):
                return
            if code_key and not is_code_live(code_key, token):
                return
            msg.send()
        logging.getLogger("plane.worker").info("Email sent successfully.")
        return
    except Exception as e:
        retry_or_log_email_error(self, e, first_wait=15)
        return


@shared_task(bind=True, max_retries=5)
def send_email_update_confirmation(self, email):
    """
    Send a confirmation email to the user after their email address has been successfully updated.

    Args:
        email: The new email address that was successfully updated
    """
    try:
        (
            EMAIL_HOST,
            EMAIL_HOST_USER,
            EMAIL_HOST_PASSWORD,
            EMAIL_PORT,
            EMAIL_USE_TLS,
            EMAIL_USE_SSL,
            EMAIL_FROM,
        ) = get_email_configuration()

        # Send the confirmation email
        subject = "Plane email address successfully updated"
        context = {"email": email}

        html_content = render_to_string("emails/user/email_updated.html", context)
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
            to=[email],
            connection=connection,
        )
        msg.attach_alternative(html_content, "text/html")
        with open_mail_connection(connection):
            msg.send()
        logging.getLogger("plane.worker").info(f"Email update confirmation sent successfully to {email}.")
        return
    except Exception as e:
        retry_or_log_email_error(self, e)
        return
