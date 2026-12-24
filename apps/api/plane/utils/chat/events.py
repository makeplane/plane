# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Tell the live server what happened, and who may hear it.

Sent after the transaction commits. Losing an event is harmless: the browser
reads again when it reconnects, so a Redis failure never fails the request.
"""

# Python imports
import json
import logging

# Django imports
from django.db import transaction

# Module imports
from plane.settings.redis import redis_instance
from plane.utils.chat import access

CHANNEL = "chat:events"
logger = logging.getLogger("plane.api")


def publish(event_type, conversation, data, recipient_ids) -> None:
    recipients = [str(i) for i in recipient_ids]
    if not recipients:
        return
    body = json.dumps(
        {
            "type": event_type,
            "recipients": recipients,
            "workspace_slug": conversation.workspace.slug,
            "conversation_id": str(conversation.id),
            "data": data,
        }
    )

    def send():
        try:
            redis_instance().publish(CHANNEL, body)
        except Exception:
            logger.warning("Could not publish a chat event", exc_info=True)

    transaction.on_commit(send)


def publish_to_members(event_type, conversation, data) -> None:
    publish(event_type, conversation, data, access.member_ids(conversation))
