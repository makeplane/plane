# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

# Module imports
from plane.app.serializers.chat import (
    MessageSerializer,
    MessageWriteSerializer,
    StateSerializer,
    announce_message,
    announce_notifications,
    message_payload,
)
from plane.db.models import ChatAttachment, ChatMessage, ChatNotification, ChatParticipant
from plane.utils.chat import access, files
from plane.utils.chat.content import clean_body, mentioned_user_ids
from plane.utils.chat.notify import notify_message

from .base import ChatBaseView

PAGE_SIZE = 50


def _older(message):
    return Q(created_at__lt=message.created_at) | Q(created_at=message.created_at, id__lt=message.id)


def _newer(message):
    return Q(created_at__gt=message.created_at) | Q(created_at=message.created_at, id__gt=message.id)


def _take(queryset, limit):
    """Up to ``limit`` rows and whether more follow."""
    rows = list(queryset[: limit + 1])
    return rows[:limit], len(rows) > limit


class ChatMessageBaseView(ChatBaseView):
    def writable_conversation(self):
        conversation = self.conversation()
        if not access.can_post(conversation):
            raise PermissionDenied("This chat is read only")
        return conversation


class ChatMessageListEndpoint(ChatMessageBaseView):
    def get(self, request, slug, conversation_id):
        messages = ChatMessage.objects.filter(conversation=self.conversation()).prefetch_related("attachments")
        newest_first = messages.order_by("-created_at", "-id")
        oldest_first = messages.order_by("created_at", "id")
        cursor = next((key for key in ("before", "after", "around") if request.query_params.get(key)), None)
        more_before = more_after = False

        if cursor is None:
            older, more_before = _take(newest_first, PAGE_SIZE)
            results = older[::-1]
        else:
            serializer = MessageSerializer(data={"id": request.query_params[cursor]})
            serializer.is_valid(raise_exception=True)
            anchor = get_object_or_404(messages, pk=serializer.validated_data["id"])
            if cursor == "before":
                older, more_before = _take(newest_first.filter(_older(anchor)), PAGE_SIZE)
                results, more_after = older[::-1], True
            elif cursor == "after":
                results, more_after = _take(oldest_first.filter(_newer(anchor)), PAGE_SIZE)
                more_before = True
            else:
                older, more_before = _take(newest_first.filter(_older(anchor)), PAGE_SIZE // 2)
                newer, more_after = _take(oldest_first.filter(_newer(anchor)), PAGE_SIZE // 2)
                results = [*older[::-1], anchor, *newer]

        return Response(
            {
                "results": [message_payload(message) for message in results],
                "has_more_before": more_before,
                "has_more_after": more_after,
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request, slug, conversation_id):
        conversation = self.writable_conversation()
        serializer = MessageWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        client_id = serializer.validated_data["client_id"]
        sent = ChatMessage.objects.filter(conversation=conversation, sender=request.user, client_id=client_id)
        existing = sent.first()
        if existing:
            return Response(message_payload(existing), status=status.HTTP_200_OK)

        file_ids = set(serializer.validated_data.get("attachment_ids", []))
        unsent = ChatAttachment.objects.filter(
            pk__in=file_ids, conversation=conversation, uploader=request.user, message__isnull=True
        )
        if unsent.count() != len(file_ids):
            raise ValidationError({"attachment_ids": "Upload the file again"})
        body_html, body_stripped = clean_body(serializer.validated_data["body_html"], has_files=bool(file_ids))
        try:
            with transaction.atomic():
                message = ChatMessage.objects.create(
                    conversation=conversation,
                    sender=request.user,
                    body_html=body_html,
                    body_stripped=body_stripped,
                    client_id=client_id,
                )
                unsent.update(message=message)
        except IntegrityError:
            return Response(message_payload(sent.get()), status=status.HTTP_200_OK)
        announce_message("message.created", message)
        announce_notifications(notify_message(message, mentioned_user_ids(body_html)))
        return Response(message_payload(message), status=status.HTTP_201_CREATED)


class ChatMessageDetailEndpoint(ChatMessageBaseView):
    def _message(self, conversation):
        return get_object_or_404(ChatMessage, conversation=conversation, pk=self.kwargs["message_id"])

    def patch(self, request, slug, conversation_id, message_id):
        conversation = self.writable_conversation()
        message = self._message(conversation)
        if message.sender_id != request.user.id:
            raise PermissionDenied("Only the sender can edit a message")
        if message.removed_at:
            return Response({"error": "This message was deleted"}, status=status.HTTP_400_BAD_REQUEST)

        mentioned_before = mentioned_user_ids(message.body_html)
        message.body_html, message.body_stripped = clean_body(
            request.data.get("body_html", ""), has_files=message.attachments.exists()
        )
        message.edited_at = timezone.now()
        message.save(update_fields=["body_html", "body_stripped", "edited_at", "updated_at", "updated_by"])
        announce_message("message.updated", message)
        added = mentioned_user_ids(message.body_html) - mentioned_before
        announce_notifications(notify_message(message, added, private_too=False))
        return Response(message_payload(message), status=status.HTTP_200_OK)

    def delete(self, request, slug, conversation_id, message_id):
        conversation = self.writable_conversation()
        message = self._message(conversation)
        if message.sender_id != request.user.id and not access.can_moderate(request.user, conversation):
            raise PermissionDenied("You cannot delete this message")
        if not message.removed_at:
            message.body_html = message.body_stripped = ""
            message.removed_at = timezone.now()
            message.save(update_fields=["body_html", "body_stripped", "removed_at", "updated_at", "updated_by"])
            ChatNotification.objects.filter(message=message).delete(soft=False)
            attachments = ChatAttachment.objects.filter(message=message)
            keys = list(attachments.values_list("file_key", flat=True))
            attachments.delete(soft=False)
            files.remove(request, keys)
            announce_message("message.removed", message)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChatReadEndpoint(ChatBaseView):
    def post(self, request, slug, conversation_id):
        conversation = self.conversation()
        now = timezone.now()
        ChatParticipant.objects.update_or_create(
            conversation=conversation, user=request.user, defaults={"last_read_at": now}
        )
        ChatNotification.objects.filter(receiver=request.user, conversation=conversation, read_at__isnull=True).update(
            read_at=now
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChatStateEndpoint(ChatBaseView):
    def post(self, request, slug, conversation_id):
        conversation = self.conversation()
        serializer = StateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ChatParticipant.objects.update_or_create(
            conversation=conversation, user=request.user, defaults={"muted": serializer.validated_data["muted"]}
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
