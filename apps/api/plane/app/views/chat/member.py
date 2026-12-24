# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The people of a private chat. Workspace and project chats follow their memberships."""

# Django imports
from django.db import transaction

# Third party imports
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

# Module imports
from plane.app.serializers.chat import (
    MembersSerializer,
    announce_conversation,
    announce_notifications,
    conversation_payload,
)
from plane.db.models import ChatParticipant
from plane.utils.chat import access
from plane.utils.chat.notify import notify_invite

from .base import ChatBaseView


class ChatPrivateBaseView(ChatBaseView):
    def private_conversation(self):
        conversation = self.conversation()
        if conversation.kind != access.Kind.PRIVATE:
            raise ValidationError({"error": "Members follow the workspace or project"})
        return conversation


class ChatMemberListEndpoint(ChatPrivateBaseView):
    def post(self, request, slug, conversation_id):
        conversation = self.private_conversation()
        serializer = MembersSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        wanted = set(serializer.validated_data["member_ids"])
        known = access.workspace_members(conversation.workspace_id).filter(member_id__in=wanted).count()
        if known != len(wanted):
            raise ValidationError({"error": "Pick members of this workspace"})

        present = set(ChatParticipant.objects.filter(conversation=conversation).values_list("user_id", flat=True))
        newcomers = wanted - present
        with transaction.atomic():
            ChatParticipant.objects.bulk_create(
                [ChatParticipant(conversation=conversation, user_id=user_id) for user_id in newcomers],
                ignore_conflicts=True,
            )
            if newcomers and conversation.direct_key:
                conversation.direct_key = None
                conversation.save(update_fields=["direct_key", "updated_at", "updated_by"])
        announce_conversation(conversation)
        announce_notifications(notify_invite(conversation, request.user, newcomers))
        return Response(conversation_payload(conversation, request.user), status=status.HTTP_200_OK)


class ChatMemberDetailEndpoint(ChatPrivateBaseView):
    def delete(self, request, slug, conversation_id, user_id):
        conversation = self.private_conversation()
        if conversation.direct_key:
            raise ValidationError({"error": "A one-to-one chat cannot be left"})
        if user_id != request.user.id and conversation.owner_id != request.user.id:
            raise PermissionDenied("Only the person who started the chat can remove others")

        participants = ChatParticipant.objects.filter(conversation=conversation)
        with transaction.atomic():
            participants.filter(user_id=user_id).delete(soft=False)
            if user_id == conversation.owner_id:
                successor = participants.order_by("joined_at", "created_at").first()
                if successor is None:
                    conversation.delete()
                else:
                    conversation.owner_id = successor.user_id
                    conversation.save(update_fields=["owner", "updated_at", "updated_by"])
        announce_conversation(conversation, extra_ids=[user_id])
        return Response(status=status.HTTP_204_NO_CONTENT)
