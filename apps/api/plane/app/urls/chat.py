# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from plane.app.views.chat import (
    ChatConversationListEndpoint,
    ChatMessageDetailEndpoint,
    ChatMessageListEndpoint,
    ChatReadEndpoint,
    ChatStateEndpoint,
)

BASE = "workspaces/<str:slug>/chat/"
CONVERSATION = BASE + "conversations/<uuid:conversation_id>/"

urlpatterns = [
    path(BASE + "conversations/", ChatConversationListEndpoint.as_view(), name="chat-conversations"),
    path(CONVERSATION + "messages/", ChatMessageListEndpoint.as_view(), name="chat-messages"),
    path(CONVERSATION + "messages/<uuid:message_id>/", ChatMessageDetailEndpoint.as_view(), name="chat-message"),
    path(CONVERSATION + "read/", ChatReadEndpoint.as_view(), name="chat-read"),
    path(CONVERSATION + "state/", ChatStateEndpoint.as_view(), name="chat-state"),
]
