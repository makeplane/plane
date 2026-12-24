# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The chat's own notifications. They never touch the work item notifications."""

# Django imports
from django.utils import timezone

# Module imports
from plane.db.models import ChatNotification, ChatParticipant
from plane.utils.chat import access

Kind = ChatNotification.Kind


def _create(receiver_id, conversation, actor_id, kind, message=None):
    return ChatNotification.objects.create(
        receiver_id=receiver_id, conversation=conversation, actor_id=actor_id, kind=kind, message=message
    )


def notify_message(message, mention_ids, private_too=True) -> list:
    """Tell the mentioned members and, in a private chat, the others who did not mute it.

    ``private_too`` is off for edits, which only tell people newly mentioned.
    """
    conversation = message.conversation
    sender = str(message.sender_id)
    members = set(access.member_ids(conversation)) - {sender}
    mentioned = members & {str(i) for i in mention_ids}
    made = [_create(user_id, conversation, sender, Kind.MENTION, message) for user_id in sorted(mentioned)]

    if private_too and conversation.kind == access.Kind.PRIVATE:
        muted = {
            str(i)
            for i in ChatParticipant.objects.filter(conversation=conversation, muted=True).values_list(
                "user_id", flat=True
            )
        }
        unread = {
            str(row.receiver_id): row
            for row in ChatNotification.objects.filter(
                conversation=conversation, kind=Kind.MESSAGE, read_at__isnull=True
            )
        }
        for user_id in sorted(members - mentioned - muted):
            row = unread.get(user_id)
            if row is None:
                made.append(_create(user_id, conversation, sender, Kind.MESSAGE, message))
                continue
            row.message, row.actor_id, row.happened_at = message, sender, timezone.now()
            row.save(update_fields=["message", "actor", "happened_at", "updated_at", "updated_by"])
            made.append(row)
    return made


def notify_invite(conversation, actor, user_ids) -> list:
    return [_create(user_id, conversation, actor.id, Kind.INVITE) for user_id in user_ids]
