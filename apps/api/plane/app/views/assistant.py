# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The assistant's conversations. A user reaches only their own."""

# Python imports
import json

# Third party imports
from rest_framework import status
from rest_framework.response import Response

# Module imports
from plane.app.permissions import ROLE, allow_permission
from plane.ai import access
from plane.assistant import memory, service, skills, tools, web
from plane.db.models import AIAction, AIConversation, Workspace

from .base import BaseAPIView

LIST_LIMIT = 30
EVERYONE = [ROLE.ADMIN, ROLE.MEMBER, ROLE.GUEST]


def _refusal(code: str, http: int) -> Response:
    return Response({"error": code, "code": code}, status=http)


def _summary(conversation) -> dict:
    return {
        "id": str(conversation.id),
        "title": conversation.title,
        "state": conversation.state,
        "updated_at": conversation.updated_at,
    }


def _detail(conversation) -> dict:
    # the pages a search found, so the user can open them; these addresses come from the search, not the model
    sources = {}
    for row in conversation.messages.filter(role="tool", content__contains='"results"'):
        try:
            found = json.loads(row.content).get("results") or []
        except (ValueError, AttributeError):
            continue
        sources[row.tool_call_id] = [{"title": r.get("title", ""), "url": r.get("url", "")} for r in found]
    messages = []
    for row in conversation.messages.exclude(role="tool"):
        calls = row.tool_calls or []
        names = [call["function"]["name"] for call in calls]
        pages = [page for call in calls if call["function"]["name"] == web.NAME for page in sources.get(call["id"], [])]
        messages.append({"id": row.id, "role": row.role, "content": row.content, "tools": names, "sources": pages})
    actions = [
        {
            "id": str(action.id),
            "message_id": action.message_id,
            "tool": action.tool,
            "preview": action.preview,
            "state": action.state,
            "result": action.result,
            "expires_at": action.expires_at,
        }
        for action in conversation.actions.all()
    ]
    return {
        **_summary(conversation),
        "error": conversation.error,
        "retry_at": conversation.retry_at,
        "model": str(conversation.model_id) if conversation.model_id else None,
        "mode": conversation.mode,
        "usage": {
            "tokens_in": conversation.tokens_in,
            "tokens_out": conversation.tokens_out,
            "context_tokens": conversation.context_tokens,
            "context_limit": conversation.context_limit,
            "answered_by": conversation.answered_by,
            "compactions": conversation.compactions,
        },
        "skills": conversation.skills,
        "memories": memory.notes(conversation),
        "plan": conversation.plan,
        "messages": messages,
        "actions": actions,
    }


class AssistantBaseView(BaseAPIView):
    def workspace(self, slug):
        """The workspace, or None when its plan does not have the assistant."""
        workspace = Workspace.objects.get(slug=slug)
        return workspace if service.enabled(workspace) else None

    def own(self, workspace, pk):
        conversation = AIConversation.objects.filter(pk=pk, workspace=workspace, user=self.request.user).first()
        if conversation is None:
            return None
        service.recover(conversation)
        service.expire_actions(conversation)
        conversation.refresh_from_db()
        return conversation


class AssistantEndpoint(AssistantBaseView):
    @allow_permission(EVERYONE, level="WORKSPACE")
    def get(self, request, slug):
        workspace = self.workspace(slug)
        if workspace is None:
            return Response({"enabled": False, "configured": False, "conversations": []})
        rows = AIConversation.objects.filter(workspace=workspace, user=request.user)[:LIST_LIMIT]
        return Response(
            {
                "enabled": True,
                "configured": service.configured(workspace, request.user),
                "modes": service.modes(workspace),
                "web_search": web.available(workspace),
                "skills": [
                    {
                        "id": str(s.pk),
                        "name": s.name,
                        "description": s.description,
                        "scope": s.scope,
                        "forced": s.scope == "workspace" and s.forced,
                    }
                    for s in skills.visible(workspace, request.user)
                ],
                # only a model that can call tools can be the assistant
                "models": [
                    access.public(m) for m in access.available(workspace, request.user).filter(supports_tools=True)
                ],
                "conversations": [_summary(row) for row in rows],
                # so the client knows which words in an answer are work item keys
                "project_keys": tools.project_keys(request.user, workspace),
            }
        )


class AssistantConversationsEndpoint(AssistantBaseView):
    @allow_permission(EVERYONE, level="WORKSPACE")
    def post(self, request, slug):
        workspace = self.workspace(slug)
        if workspace is None:
            return _refusal("not_available", status.HTTP_403_FORBIDDEN)
        conversation = AIConversation.objects.create(workspace=workspace, user=request.user)
        try:
            service.send(
                conversation,
                request.data.get("message"),
                request.data.get("context"),
                request.data.get("model"),
                request.data.get("mode"),
                request.data.get("skills"),
            )
        except service.Refused as error:
            conversation.delete()
            return _refusal(error.code, error.status)
        conversation.refresh_from_db()
        return Response(_detail(conversation), status=status.HTTP_201_CREATED)


class AssistantConversationEndpoint(AssistantBaseView):
    @allow_permission(EVERYONE, level="WORKSPACE")
    def get(self, request, slug, pk):
        workspace = self.workspace(slug)
        if workspace is None:
            return _refusal("not_available", status.HTTP_403_FORBIDDEN)
        conversation = self.own(workspace, pk)
        if conversation is None:
            return _refusal("not_found", status.HTTP_404_NOT_FOUND)
        return Response(_detail(conversation))

    @allow_permission(EVERYONE, level="WORKSPACE")
    def delete(self, request, slug, pk):
        # their own data stays theirs to remove, whatever the plan says today
        AIConversation.objects.filter(pk=pk, workspace__slug=slug, user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AssistantMessagesEndpoint(AssistantBaseView):
    @allow_permission(EVERYONE, level="WORKSPACE")
    def post(self, request, slug, pk):
        workspace = self.workspace(slug)
        if workspace is None:
            return _refusal("not_available", status.HTTP_403_FORBIDDEN)
        conversation = self.own(workspace, pk)
        if conversation is None:
            return _refusal("not_found", status.HTTP_404_NOT_FOUND)
        try:
            service.send(
                conversation,
                request.data.get("message"),
                request.data.get("context"),
                request.data.get("model"),
                request.data.get("mode"),
                request.data.get("skills"),
            )
        except service.Refused as error:
            return _refusal(error.code, error.status)
        conversation.refresh_from_db()
        return Response(_detail(conversation))


class AssistantActionEndpoint(AssistantBaseView):
    @allow_permission(EVERYONE, level="WORKSPACE")
    def post(self, request, slug, pk, decision):
        workspace = self.workspace(slug)
        if workspace is None:
            return _refusal("not_available", status.HTTP_403_FORBIDDEN)
        action = (
            AIAction.objects.filter(pk=pk, conversation__workspace=workspace, conversation__user=request.user)
            .select_related("conversation__workspace", "conversation__user")
            .first()
        )
        if action is None:
            return _refusal("not_found", status.HTTP_404_NOT_FOUND)
        try:
            (service.approve if decision == "approve" else service.reject)(action)
        except service.Refused as error:
            return _refusal(error.code, error.status)
        conversation = action.conversation
        conversation.refresh_from_db()
        return Response(_detail(conversation))
