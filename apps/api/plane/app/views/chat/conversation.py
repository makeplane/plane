# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.serializers.chat import (
    ConversationCreateSerializer,
    RenameSerializer,
    announce_conversation,
    announce_notifications,
    conversation_payload,
    conversation_payloads,
)
from plane.utils.chat import access
from plane.utils.chat.notify import notify_invite

from .base import ChatBaseView


class ChatConversationListEndpoint(ChatBaseView):
    def get(self, request, slug):
        workspace = self.workspace()
        access.ensure_group_conversations(workspace, request.user)
        rows = access.conversations_for(request.user, workspace)
        return Response(conversation_payloads(rows, request.user), status=status.HTTP_200_OK)

    def post(self, request, slug):
        serializer = ConversationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        workspace = self.workspace()
        others = list(dict.fromkeys(i for i in serializer.validated_data["member_ids"] if i != request.user.id))
        known = access.workspace_members(workspace.id).filter(member_id__in=others).count()
        if not others or known != len(others):
            return Response({"error": "Pick members of this workspace"}, status=status.HTTP_400_BAD_REQUEST)

        if len(others) == 1:
            conversation, created = access.get_or_create_direct(workspace, request.user, others[0])
        else:
            name = serializer.validated_data.get("name", "")
            conversation, created = access.create_private(workspace, request.user, others, name=name), True
            announce_notifications(notify_invite(conversation, request.user, others))

        if created:
            announce_conversation(conversation)
        payload = conversation_payload(conversation, request.user)
        return Response(payload, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class ChatConversationDetailEndpoint(ChatBaseView):
    def patch(self, request, slug, conversation_id):
        conversation = self.conversation()
        if conversation.kind != access.Kind.PRIVATE or conversation.direct_key:
            return Response({"error": "This chat has no name of its own"}, status=status.HTTP_400_BAD_REQUEST)
        serializer = RenameSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation.name = serializer.validated_data["name"]
        conversation.save(update_fields=["name", "updated_at", "updated_by"])
        announce_conversation(conversation)
        return Response(conversation_payload(conversation, request.user), status=status.HTTP_200_OK)
