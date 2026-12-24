# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.serializers.chat import ConversationCreateSerializer, conversation_payloads
from plane.db.models import ChatConversation
from plane.utils.chat import access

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

        payload = conversation_payloads(ChatConversation.objects.filter(pk=conversation.pk), request.user)[0]
        return Response(payload, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
