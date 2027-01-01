# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import logging
import re
from datetime import datetime

from bs4 import BeautifulSoup

# Third party imports
from celery import shared_task
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string

# Django imports
from django.utils import timezone
from django.utils.html import escape
from django.utils.safestring import mark_safe

# Module imports
from plane.db.models import EmailNotificationLog, Issue, User
from plane.license.utils.instance_value import get_email_configuration
from plane.settings.redis import redis_instance
from plane.utils.email import generate_plain_text_from_html
from plane.utils.exception_logger import log_exception


def remove_unwanted_characters(input_text):
    # Remove only control characters and potentially problematic characters for email subjects
    processed_text = re.sub(r"[\x00-\x1F\x7F-\x9F]", "", input_text)
    return processed_text


# acquire and delete redis lock
def acquire_lock(lock_id, expire_time=300):
    redis_client = redis_instance()
    """Attempt to acquire a lock with a specified expiration time."""
    return redis_client.set(lock_id, "true", nx=True, ex=expire_time)


def release_lock(lock_id):
    """Release a lock."""
    redis_client = redis_instance()
    redis_client.delete(lock_id)


@shared_task
def stack_email_notification():
    # get all email notifications
    email_notifications = EmailNotificationLog.objects.filter(processed_at__isnull=True).order_by("receiver").values()

    # Create the below format for each of the issues
    # {"issue_id" : { "actor_id1": [ { data }, { data } ], "actor_id2": [ { data }, { data } ] }}

    # Convert to unique receivers list
    receivers = list(set([str(notification.get("receiver_id")) for notification in email_notifications]))
    processed_notifications = []
    emails_to_send = []
    # Loop through all the issues to create the emails
    for receiver_id in receivers:
        # Notification triggered for the receiver
        receiver_notifications = [
            notification for notification in email_notifications if str(notification.get("receiver_id")) == receiver_id
        ]
        # create payload for all issues
        payload = {}
        # log ids per issue, so each email only marks its own logs as sent
        email_notification_ids = {}
        for receiver_notification in receiver_notifications:
            issue_id = receiver_notification.get("entity_identifier")
            payload.setdefault(issue_id, {}).setdefault(str(receiver_notification.get("triggered_by_id")), []).append(
                receiver_notification.get("data")
            )
            # append processed notifications
            processed_notifications.append(receiver_notification.get("id"))
            email_notification_ids.setdefault(issue_id, []).append(receiver_notification.get("id"))

        for issue_id, notification_data in payload.items():
            emails_to_send.append((issue_id, notification_data, receiver_id, email_notification_ids[issue_id]))

    # Mark the logs processed before dispatching, so this update never races the
    # send tasks' `sent_at` updates on the same rows
    EmailNotificationLog.objects.filter(pk__in=processed_notifications).update(processed_at=timezone.now())

    # Create emails for all the issues
    for issue_id, notification_data, receiver_id, ids in emails_to_send:
        send_email_notification.delay(
            issue_id=issue_id,
            notification_data=notification_data,
            receiver_id=receiver_id,
            email_notification_ids=ids,
        )


def create_payload(notification_data):
    # return format {"actor_id":  { "key": { "old_value": [], "new_value": [] } }}
    data = {}
    for actor_id, changes in notification_data.items():
        for change in changes:
            issue_activity = change.get("issue_activity")
            if issue_activity:  # Ensure issue_activity is not None
                field = issue_activity.get("field")
                old_value = str(issue_activity.get("old_value"))
                new_value = str(issue_activity.get("new_value"))

                # Append old_value if it's not empty and not already in the list
                if old_value:
                    (
                        data.setdefault(actor_id, {})
                        .setdefault(field, {})
                        .setdefault("old_value", [])
                        .append(old_value)
                        if old_value not in data.setdefault(actor_id, {}).setdefault(field, {}).get("old_value", [])
                        else None
                    )

                # Append new_value if it's not empty and not already in the list
                if new_value:
                    (
                        data.setdefault(actor_id, {})
                        .setdefault(field, {})
                        .setdefault("new_value", [])
                        .append(new_value)
                        if new_value not in data.setdefault(actor_id, {}).setdefault(field, {}).get("new_value", [])
                        else None
                    )

                if not data.get(actor_id, {}).get("activity_time", False):
                    data[actor_id]["activity_time"] = str(
                        datetime.fromisoformat(issue_activity.get("activity_time").rstrip("Z")).strftime(
                            "%Y-%m-%d %H:%M:%S"
                        )
                    )

    return data


def process_mention(mention_component):
    soup = BeautifulSoup(mention_component, "html.parser")
    mentions = soup.find_all("mention-component")
    for mention in mentions:
        user_id = mention["entity_identifier"]
        user = User.objects.get(pk=user_id)
        user_name = user.display_name
        highlighted_name = f"@{user_name}"
        mention.replace_with(highlighted_name)
    return str(soup)


def process_html_content(content):
    if content is None:
        return None
    processed_content_list = []
    for html_content in content:
        processed_content = process_mention(html_content)
        processed_content_list.append(processed_content)
    return processed_content_list


# Block level tags that end a line in the plain text version of a comment
COMMENT_BLOCK_TAGS = ["p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote", "pre", "tr"]
# Hold blocks that end their own lines
COMMENT_CONTAINER_TAGS = ["ul", "ol", "table"]


def unfinished_line(previous_nodes):
    """Whether the text just before a point, back to the nearest block, still needs a line break.

    ``previous_nodes`` are the nodes before that point, nearest first.
    """
    for node in previous_nodes:
        if node.name in [*COMMENT_BLOCK_TAGS, *COMMENT_CONTAINER_TAGS]:
            return False
        text = node.get_text()
        if text.strip():
            return not text.rstrip(" ").endswith("\n")
        if "\n" in text:
            return False
    return False


def comment_html_to_text(comment_html):
    """Plain text for the email from a comment's rich text.

    Every tag is dropped, so nothing from the comment can become markup in the email (the template escapes the
    result). Paragraphs, line breaks and list items are kept as line breaks so a multi paragraph comment is not
    squashed into one block.
    """
    if comment_html is None:
        return None
    soup = BeautifulSoup(comment_html, "html.parser")
    for br in soup.find_all("br"):
        br.append("\n")
    # Text directly inside a block, next to a nested one (a list item holding a list), goes on its own line
    for block in soup.find_all([*COMMENT_BLOCK_TAGS, *COMMENT_CONTAINER_TAGS]):
        if unfinished_line(block.previous_siblings):
            if block.name == "li":
                block.insert_before("\n")  # not inside, the bullet goes there
            else:
                block.insert(0, "\n")
    for li in soup.find_all("li"):
        nodes = [node for node in li.contents if node.name or node.get_text().strip()]
        own = next((node for node in nodes if node.name not in ["ul", "ol"]), None)
        # The bullet marks the item's own text, which can come after a nested list or be missing
        if not nodes or own is nodes[0]:
            li.insert(0, "\u2022 ")
        elif own:
            own.insert_before("\u2022 ")
    for block in soup.find_all(COMMENT_BLOCK_TAGS):
        # A block that holds other blocks (a list item wrapping a paragraph) gets its line break from the inner one
        if not block.find(COMMENT_BLOCK_TAGS) or unfinished_line(reversed(block.contents)):
            block.append("\n")
    for cell in soup.find_all(["td", "th"]):
        previous_cell = cell.find_previous_sibling(["td", "th"])
        if previous_cell and not previous_cell.get_text().endswith("\n"):
            previous_cell.append(" ")
    text = soup.get_text().replace("\r\n", "\n")
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def comment_text_to_email_html(text):
    """Escape the text from ``comment_html_to_text`` and turn its line breaks into ``<br>``.

    The newline is kept after each ``<br>`` so the text/plain part of the email, which is made by stripping the
    tags, still has the line breaks (Django's ``linebreaksbr`` filter would replace the newline).
    """
    if text is None:
        return None
    # Safe to mark: the text is escaped first, so the only markup in the result is the <br> added here
    return mark_safe(escape(text).replace("\n", "<br>\n"))


def comments_html_to_text(content):
    if content is None:
        return None
    return [comment_text_to_email_html(comment_html_to_text(html_content)) for html_content in content]


@shared_task
def send_email_notification(issue_id, notification_data, receiver_id, email_notification_ids):
    # Convert UUIDs to a sorted, concatenated string
    sorted_ids = sorted(email_notification_ids)
    ids_str = "_".join(str(id) for id in sorted_ids)
    lock_id = f"send_email_notif_{issue_id}_{receiver_id}_{ids_str}"

    # acquire the lock for sending emails
    try:
        if acquire_lock(lock_id=lock_id):
            # get the redis instance
            ri = redis_instance()
            base_api = ri.get(str(issue_id)).decode() if ri.get(str(issue_id)) else None

            # Skip if base api is not present
            if not base_api:
                return

            data = create_payload(notification_data=notification_data)

            # Get email configurations
            (
                EMAIL_HOST,
                EMAIL_HOST_USER,
                EMAIL_HOST_PASSWORD,
                EMAIL_PORT,
                EMAIL_USE_TLS,
                EMAIL_USE_SSL,
                EMAIL_FROM,
            ) = get_email_configuration()

            receiver = User.objects.get(pk=receiver_id)
            issue = Issue.objects.get(pk=issue_id)
            template_data = []
            total_changes = 0
            comments = []
            actors_involved = []
            for actor_id, changes in data.items():
                actor = User.objects.get(pk=actor_id)
                # Only an avatar uploaded to this instance; the avatar text field never becomes an image address
                avatar_path = actor.avatar_asset.asset_url if actor.avatar_asset else None
                actor_avatar_url = f"{base_api}{avatar_path}" if avatar_path else ""
                total_changes = total_changes + len(changes)
                comment = changes.pop("comment", False)
                mention = changes.pop("mention", False)
                actors_involved.append(actor_id)
                if comment:
                    comment["new_value"] = comments_html_to_text(comment.get("new_value"))
                    comments.append(
                        {
                            "actor_comments": comment,
                            "actor_detail": {
                                "avatar_url": actor_avatar_url,
                                "first_name": actor.first_name,
                                "last_name": actor.last_name,
                            },
                        }
                    )
                if mention:
                    mention["new_value"] = comments_html_to_text(process_html_content(mention.get("new_value")))
                    mention["old_value"] = process_html_content(mention.get("old_value"))
                    comments.append(
                        {
                            "actor_comments": mention,
                            "actor_detail": {
                                "avatar_url": actor_avatar_url,
                                "first_name": actor.first_name,
                                "last_name": actor.last_name,
                            },
                        }
                    )
                activity_time = changes.pop("activity_time")
                # Parse the input string into a datetime object
                formatted_time = datetime.strptime(activity_time, "%Y-%m-%d %H:%M:%S").strftime("%H:%M %p")

                if changes:
                    template_data.append(
                        {
                            "actor_detail": {
                                "avatar_url": actor_avatar_url,
                                "first_name": actor.first_name,
                                "last_name": actor.last_name,
                            },
                            "changes": changes,
                            "issue_details": {
                                "name": issue.name,
                                "identifier": f"{issue.project.identifier}-{issue.sequence_id}",
                            },
                            "activity_time": str(formatted_time),
                        }
                    )

            summary = "Updates were made to the issue by"

            # Send the mail
            subject = f"{issue.project.identifier}-{issue.sequence_id} {remove_unwanted_characters(issue.name)}"
            context = {
                "data": template_data,
                "summary": summary,
                "actors_involved": len(set(actors_involved)),
                "issue": {
                    "issue_identifier": f"{str(issue.project.identifier)}-{str(issue.sequence_id)}",
                    "name": issue.name,
                    "issue_url": f"{base_api}/{str(issue.project.workspace.slug)}/projects/{str(issue.project.id)}/issues/{str(issue.id)}",  # noqa: E501
                },
                "receiver": {"email": receiver.email},
                "issue_url": f"{base_api}/{str(issue.project.workspace.slug)}/projects/{str(issue.project.id)}/issues/{str(issue.id)}",  # noqa: E501
                "project_url": f"{base_api}/{str(issue.project.workspace.slug)}/projects/{str(issue.project.id)}/issues/",  # noqa: E501
                "workspace": str(issue.project.workspace.slug),
                "project": str(issue.project.name),
                "user_preference": f"{base_api}/{str(issue.project.workspace.slug)}/settings/account/notifications/",
                "comments": comments,
                "entity_type": "issue",
            }
            html_content = render_to_string("emails/notifications/issue-updates.html", context)
            text_content = generate_plain_text_from_html(html_content)

            try:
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
                    to=[receiver.email],
                    connection=connection,
                )
                msg.attach_alternative(html_content, "text/html")
                msg.send()
                logging.getLogger("plane.worker").info("Email Sent Successfully")

                # Update the logs
                EmailNotificationLog.objects.filter(pk__in=email_notification_ids).update(sent_at=timezone.now())

                # release the lock
                release_lock(lock_id=lock_id)
                return
            except Exception as e:
                log_exception(e)
                # release the lock
                release_lock(lock_id=lock_id)
                return
        else:
            logging.getLogger("plane.worker").info("Duplicate email received skipping")
            return
    except (Issue.DoesNotExist, User.DoesNotExist):
        release_lock(lock_id=lock_id)
        return
    except Exception as e:
        log_exception(e)
        release_lock(lock_id=lock_id)
        return
