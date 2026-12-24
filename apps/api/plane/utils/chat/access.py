# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Who is in which chat. The only place that decides it."""

# Django imports
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404

# Module imports
from plane.db.models import ChatConversation, ChatParticipant, ProjectMember, WorkspaceMember

ADMIN_ROLE = 20
Kind = ChatConversation.Kind


def workspace_members(workspace_id):
    """Active people of the workspace; bots never chat."""
    return WorkspaceMember.objects.filter(workspace_id=workspace_id, is_active=True, member__is_bot=False)


def _project_members(**filters):
    return ProjectMember.objects.filter(is_active=True, member__is_bot=False, **filters)


def conversations_for(user, workspace):
    """Every conversation of the workspace the user is in right now."""
    if not workspace_members(workspace.id).filter(member=user).exists():
        return ChatConversation.objects.none()
    mine = _project_members(workspace=workspace, member=user).values("project_id")
    private = ChatParticipant.objects.filter(user=user, conversation__workspace=workspace).values("conversation_id")
    return ChatConversation.objects.filter(
        Q(kind=Kind.WORKSPACE) | Q(kind=Kind.PROJECT, project_id__in=mine) | Q(kind=Kind.PRIVATE, id__in=private),
        workspace=workspace,
    )


def member_ids(conversation, workspace_ids=None):
    """The ids of everyone in the conversation, as strings."""
    if workspace_ids is None:
        workspace_ids = {
            str(i) for i in workspace_members(conversation.workspace_id).values_list("member_id", flat=True)
        }
    if conversation.kind == Kind.WORKSPACE:
        return sorted(workspace_ids)
    if conversation.kind == Kind.PROJECT:
        found = _project_members(project_id=conversation.project_id).values_list("member_id", flat=True)
    else:
        found = ChatParticipant.objects.filter(conversation=conversation).values_list("user_id", flat=True)
    return sorted(str(i) for i in found if str(i) in workspace_ids)


def get_conversation_or_404(user, workspace, conversation_id):
    conversation = conversations_for(user, workspace).select_related("project").filter(pk=conversation_id).first()
    if conversation is None:
        raise Http404
    return conversation


def can_post(conversation) -> bool:
    return not (conversation.kind == Kind.PROJECT and conversation.project.archived_at)


def can_moderate(user, conversation) -> bool:
    """Whether the user may remove other people's messages."""
    if conversation.kind == Kind.WORKSPACE:
        return workspace_members(conversation.workspace_id).filter(member=user, role=ADMIN_ROLE).exists()
    if conversation.kind == Kind.PROJECT:
        return _project_members(project_id=conversation.project_id, member=user, role=ADMIN_ROLE).exists()
    return False


def ensure_group_conversations(workspace, user) -> None:
    """Create the workspace and project chats that are missing, and the user's read state.

    ``joined_at`` is when the person joined the workspace or project, so what was
    written since then counts as unread even before they first open the chat.
    """
    membership = workspace_members(workspace.id).filter(member=user).first()
    if membership is None:
        return
    group, _ = ChatConversation.objects.get_or_create(workspace=workspace, kind=Kind.WORKSPACE)
    joined = {group.id: membership.created_at}

    projects = dict(_project_members(workspace=workspace, member=user).values_list("project_id", "created_at"))
    existing = dict(
        ChatConversation.objects.filter(kind=Kind.PROJECT, project_id__in=projects).values_list("project_id", "id")
    )
    for project_id, since in projects.items():
        conversation_id = existing.get(project_id)
        if conversation_id is None:
            conversation_id = ChatConversation.objects.get_or_create(
                workspace=workspace, project_id=project_id, kind=Kind.PROJECT
            )[0].id
        joined[conversation_id] = since

    have = set(
        ChatParticipant.objects.filter(user=user, conversation_id__in=joined).values_list("conversation_id", flat=True)
    )
    ChatParticipant.objects.bulk_create(
        [
            ChatParticipant(conversation_id=conversation_id, user=user, joined_at=since)
            for conversation_id, since in joined.items()
            if conversation_id not in have
        ],
        ignore_conflicts=True,
    )


def direct_key(first_id, second_id) -> str:
    return ":".join(sorted((str(first_id), str(second_id))))


def find_direct(workspace, key):
    return ChatConversation.objects.filter(workspace=workspace, direct_key=key).first()


def create_private(workspace, owner, other_ids, name="", key=None):
    conversation = ChatConversation.objects.create(
        workspace=workspace, kind=Kind.PRIVATE, owner=owner, name=name, direct_key=key
    )
    ChatParticipant.objects.bulk_create(
        [ChatParticipant(conversation=conversation, user_id=user_id) for user_id in [owner.id, *other_ids]]
    )
    return conversation


def get_or_create_direct(workspace, user, other_id):
    """(conversation, created) of the one-to-one chat of two people."""
    key = direct_key(user.id, other_id)
    found = find_direct(workspace, key)
    if found:
        return found, False
    try:
        with transaction.atomic():
            return create_private(workspace, user, [other_id], key=key), True
    except IntegrityError:
        # the other person started it at the same moment
        return find_direct(workspace, key), False
