# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from plane.app.views.chat import (
    ChatConversationDetailEndpoint,
    ChatConversationListEndpoint,
    ChatFileDetailEndpoint,
    ChatFileListEndpoint,
    ChatMemberDetailEndpoint,
    ChatMemberListEndpoint,
    ChatMessageDetailEndpoint,
    ChatMessageListEndpoint,
    ChatNotificationListEndpoint,
    ChatNotificationReadEndpoint,
    ChatReadEndpoint,
    ChatStateEndpoint,
)

BASE = "workspaces/<str:slug>/chat/"
CONVERSATION = BASE + "conversations/<uuid:conversation_id>/"

urlpatterns = [
    path(BASE + "conversations/", ChatConversationListEndpoint.as_view(), name="chat-conversations"),
    path(BASE + "notifications/", ChatNotificationListEndpoint.as_view(), name="chat-notifications"),
    path(BASE + "notifications/read/", ChatNotificationReadEndpoint.as_view(), name="chat-notifications-read"),
    path(CONVERSATION, ChatConversationDetailEndpoint.as_view(), name="chat-conversation"),
    path(CONVERSATION + "members/", ChatMemberListEndpoint.as_view(), name="chat-members"),
    path(CONVERSATION + "members/<uuid:user_id>/", ChatMemberDetailEndpoint.as_view(), name="chat-member"),
    path(CONVERSATION + "messages/", ChatMessageListEndpoint.as_view(), name="chat-messages"),
    path(CONVERSATION + "messages/<uuid:message_id>/", ChatMessageDetailEndpoint.as_view(), name="chat-message"),
    path(CONVERSATION + "files/", ChatFileListEndpoint.as_view(), name="chat-files"),
    path(CONVERSATION + "files/<uuid:file_id>/", ChatFileDetailEndpoint.as_view(), name="chat-file"),
    path(CONVERSATION + "read/", ChatReadEndpoint.as_view(), name="chat-read"),
    path(CONVERSATION + "state/", ChatStateEndpoint.as_view(), name="chat-state"),
]
