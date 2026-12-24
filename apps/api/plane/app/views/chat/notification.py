# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Django imports
from django.utils import timezone

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.serializers.chat import NotificationReadSerializer, notification_payload
from plane.db.models import ChatNotification
from plane.utils.chat import access

from .base import ChatBaseView

LIMIT = 50


class ChatNotificationBaseView(ChatBaseView):
    def mine(self):
        """My notifications of the chats I can still open."""
        conversations = access.conversations_for(self.request.user, self.workspace()).values("id")
        return ChatNotification.objects.filter(receiver=self.request.user, conversation_id__in=conversations)


class ChatNotificationListEndpoint(ChatNotificationBaseView):
    def get(self, request, slug):
        rows = self.mine().select_related("message")[:LIMIT]
        return Response([notification_payload(row) for row in rows], status=status.HTTP_200_OK)


class ChatNotificationReadEndpoint(ChatNotificationBaseView):
    def post(self, request, slug):
        serializer = NotificationReadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rows = self.mine().filter(read_at__isnull=True)
        ids = serializer.validated_data.get("ids")
        if ids:
            rows = rows.filter(pk__in=ids)
        rows.update(read_at=timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)
