# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import html
import logging
import re
import smtplib
import ssl
from contextlib import contextmanager

# Django imports
from django.utils.html import strip_tags

# Module imports
from plane.utils.exception_logger import log_exception
from plane.utils.url import contains_url

# Seconds to wait while connecting, for each address of the mail server, and then for each of its answers
CONNECT_TIMEOUT = 30
ANSWER_TIMEOUT = 300

_STYLE_OPEN_RE = re.compile(r"<style", re.IGNORECASE)
_STYLE_CLOSE_RE = re.compile(r"</style>", re.IGNORECASE)


def _remove_style_blocks(html_content):
    """
    Remove `<style ...>...</style>` blocks (case-insensitive) in a single
    forward scan, leaving the surrounding content unchanged.
    """
    parts = []
    pos = 0
    while start := _STYLE_OPEN_RE.search(html_content, pos):
        tag_end = html_content.find(">", start.end())
        if tag_end == -1:
            break
        close = _STYLE_CLOSE_RE.search(html_content, tag_end + 1)
        if close is None:
            break
        parts.append(html_content[pos : start.start()])
        pos = close.end()
    parts.append(html_content[pos:])
    return "".join(parts)


def generate_plain_text_from_html(html_content):
    """
    Generate clean plain text from HTML email template.
    Removes all HTML tags, CSS styles, and excessive whitespace, and decodes
    HTML character references so the text/plain part reads as literal text.

    Args:
        html_content (str): The HTML content to convert to plain text

    Returns:
        str: Clean plain text without HTML tags, styles, excessive whitespace,
            or HTML character references
    """
    # Remove style tags and their content
    html_content = _remove_style_blocks(html_content)

    # Strip HTML tags, then decode character references. `strip_tags` re-emits
    # entity refs verbatim, so URLs escaped for the HTML part would otherwise
    # reach the text/plain part as `?a=1&amp;b=2` and break when pasted.
    text_content = html.unescape(strip_tags(html_content))

    # Remove excessive empty lines
    text_content = re.sub(r"\n\s*\n\s*\n+", "\n\n", text_content)

    # Ensure there's a leading and trailing whitespace
    text_content = "\n\n" + text_content.lstrip().rstrip() + "\n\n"

    return text_content


def get_name_for_email(user):
    """Return the name an email shows for a user: a one-line name without a URL, or else the email address."""
    for name in (user.first_name, user.display_name):
        # An email subject cannot contain line breaks
        name = " ".join(name.split())
        if name and not contains_url(name):
            return name
    return user.email


@contextmanager
def open_mail_connection(connection):
    """
    Keep `connection` open for the block. Connecting times out sooner than sending.

    A server can take an email and be slow to confirm it. Giving up at that point
    would make the retry send a second copy.
    """
    connection.timeout = CONNECT_TIMEOUT
    with connection:
        smtp = getattr(connection, "connection", None)
        if isinstance(smtp, smtplib.SMTP):
            smtp.sock.settimeout(ANSWER_TIMEOUT)
        yield


def is_temporary_email_error(error):
    """True if the mail server was unreachable or answered with a 4xx code."""
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return all(400 <= code < 500 for code, _ in error.recipients.values())
    if isinstance(error, smtplib.SMTPResponseException):
        return 400 <= error.smtp_code < 500
    if isinstance(error, smtplib.SMTPServerDisconnected):
        return True
    # Both are OSErrors, but they need a settings change
    if isinstance(error, (smtplib.SMTPException, ssl.SSLCertVerificationError)):
        return False
    return isinstance(error, OSError)


def retry_or_log_email_error(task, error, first_wait=60):
    """
    Retry an email task after a temporary error, doubling the wait each time.
    Permanent errors and the last failed attempt are only logged.

    Args:
        task: The bound Celery task (`self`)
        error: The exception the task caught
        first_wait: Seconds before the first retry
    """
    if is_temporary_email_error(error) and task.request.retries < task.max_retries:
        wait = first_wait * 2**task.request.retries
        # Not log_exception: production only prints errors from its logger
        logging.getLogger("plane.worker").warning(f"{task.name} failed, retrying in {wait} seconds: {error}")
        raise task.retry(exc=error, countdown=wait)
    log_exception(error)
