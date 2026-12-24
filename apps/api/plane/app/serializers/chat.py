# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What the chat endpoints accept and return."""

# Django imports
from django.db.models import Count, IntegerField, Max, OuterRef, Subquery
from django.db.models.functions import Coalesce

# Third party imports
from rest_framework import serializers

# Module imports
from plane.db.models import ChatConversation, ChatMessage, ChatParticipant
from plane.utils.chat import access
from plane.utils.chat.events import publish, publish_to_members
from plane.utils.chat.files import MAX_FILES_PER_MESSAGE


class ConversationCreateSerializer(serializers.Serializer):
    member_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)
    name = serializers.CharField(max_length=80, required=False, allow_blank=True)


class NotificationReadSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.UUIDField(), required=False)


def _preview(message):
    """The text of a message, or the names of its files when it has none."""
    return (message.body_stripped or ", ".join(row.name for row in message.attachments.all()))[:140]


def notification_payload(row):
    return {
        "id": str(row.id),
        "kind": row.kind,
        "conversation_id": str(row.conversation_id),
        "message_id": str(row.message_id) if row.message_id else None,
        "actor_id": str(row.actor_id) if row.actor_id else None,
        "preview": _preview(row.message) if row.message else "",
        "read_at": row.read_at.isoformat() if row.read_at else None,
        "created_at": row.happened_at.isoformat(),
    }


class MembersSerializer(serializers.Serializer):
    member_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class RenameSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80, allow_blank=True)


class MessageSerializer(serializers.Serializer):
    """A message named in the query string."""

    id = serializers.UUIDField()


class MessageWriteSerializer(serializers.Serializer):
    body_html = serializers.CharField(allow_blank=True, trim_whitespace=False)
    client_id = serializers.UUIDField()
    attachment_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, max_length=MAX_FILES_PER_MESSAGE
    )


class StateSerializer(serializers.Serializer):
    muted = serializers.BooleanField()


def attachment_payload(attachment):
    return {
        "id": str(attachment.id),
        "name": attachment.name,
        "size": attachment.size,
        "content_type": attachment.content_type,
    }


def message_payload(message):
    return {
        "id": str(message.id),
        "conversation_id": str(message.conversation_id),
        "sender_id": str(message.sender_id),
        "body_html": message.body_html,
        "client_id": str(message.client_id),
        "created_at": message.created_at.isoformat(),
        "edited_at": message.edited_at.isoformat() if message.edited_at else None,
        "is_removed": message.removed_at is not None,
        "attachments": [attachment_payload(row) for row in message.attachments.all()],
    }


def conversation_payloads(queryset, user):
    """The conversations as the sidebar needs them, with the user's unread counts."""
    mine = ChatParticipant.objects.filter(conversation=OuterRef("pk"), user=user)
    unread = (
        ChatMessage.objects.filter(
            conversation=OuterRef("pk"), removed_at__isnull=True, created_at__gt=OuterRef("read_since")
        )
        .exclude(sender=user)
        .order_by()
        .values("conversation")
        .annotate(total=Count("id"))
        .values("total")
    )
    rows = list(
        queryset.select_related("project")
        .annotate(
            read_since=Subquery(mine.annotate(since=Coalesce("last_read_at", "joined_at")).values("since")[:1]),
            is_muted=Subquery(mine.values("muted")[:1]),
            last_message_at=Max("messages__created_at"),
        )
        .annotate(unread_count=Coalesce(Subquery(unread, output_field=IntegerField()), 0))
    )
    if not rows:
        return []

    everyone = {str(i) for i in access.workspace_members(rows[0].workspace_id).values_list("member_id", flat=True)}
    return [
        {
            "id": str(row.id),
            "kind": row.kind,
            "project_id": str(row.project_id) if row.project_id else None,
            "name": row.name,
            "owner_id": str(row.owner_id) if row.owner_id else None,
            "is_direct": row.direct_key is not None,
            "member_ids": access.member_ids(row, everyone),
            "unread_count": row.unread_count,
            "muted": bool(row.is_muted),
            "last_message_at": row.last_message_at,
            "can_post": access.can_post(row),
            "can_moderate": access.can_moderate(user, row),
        }
        for row in rows
    ]


def conversation_payload(conversation, user):
    """One conversation in the shape of the list."""
    return conversation_payloads(ChatConversation.objects.filter(pk=conversation.pk), user)[0]


def announce_message(event_type, message):
    publish_to_members(event_type, message.conversation, message_payload(message))


def announce_conversation(conversation, extra_ids=()):
    """The list changed for these people; each reads it again."""
    publish("conversation.updated", conversation, {}, [*access.member_ids(conversation), *extra_ids])


def announce_notifications(rows):
    for row in rows:
        publish("notification.created", row.conversation, notification_payload(row), [row.receiver_id])
