# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path, re_path

from plane.app.views.assistant import (
    AssistantActionEndpoint,
    AssistantConversationEndpoint,
    AssistantConversationsEndpoint,
    AssistantEndpoint,
    AssistantMessagesEndpoint,
)

BASE = "workspaces/<str:slug>/assistant/"

urlpatterns = [
    path(BASE, AssistantEndpoint.as_view(), name="assistant"),
    path(f"{BASE}conversations/", AssistantConversationsEndpoint.as_view(), name="assistant-conversations"),
    path(f"{BASE}conversations/<uuid:pk>/", AssistantConversationEndpoint.as_view(), name="assistant-conversation"),
    path(f"{BASE}conversations/<uuid:pk>/messages/", AssistantMessagesEndpoint.as_view(), name="assistant-messages"),
    re_path(
        r"^workspaces/(?P<slug>[^/]+)/assistant/actions/(?P<pk>[0-9a-f-]{36})/(?P<decision>approve|reject)/$",
        AssistantActionEndpoint.as_view(),
        name="assistant-action",
    ),
]
