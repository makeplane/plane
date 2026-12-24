# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Chat inside a workspace: the workspace's conversation, one per project, and private ones.

Who is in a workspace or project conversation is read from the memberships, never
stored here. ``ChatParticipant`` is the membership only of a private conversation;
for the others it holds a person's read and mute state.
"""

# Django imports
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

# Module imports
from .base import BaseModel


class ChatConversation(BaseModel):
    class Kind(models.TextChoices):
        WORKSPACE = "workspace"
        PROJECT = "project"
        PRIVATE = "private"

    workspace = models.ForeignKey("db.Workspace", related_name="chat_conversations", on_delete=models.CASCADE)
    project = models.ForeignKey(
        "db.Project", related_name="chat_conversations", on_delete=models.CASCADE, null=True, blank=True
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    name = models.CharField(max_length=80, blank=True, default="")
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="owned_chats", on_delete=models.SET_NULL, null=True, blank=True
    )
    # the two user ids of a one-to-one chat; emptied when a third person joins
    direct_key = models.CharField(max_length=80, null=True, blank=True)

    class Meta:
        db_table = "chat_conversations"
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=["workspace"],
                condition=Q(kind="workspace", deleted_at__isnull=True),
                name="chat_one_per_workspace",
            ),
            models.UniqueConstraint(
                fields=["project"],
                condition=Q(kind="project", deleted_at__isnull=True),
                name="chat_one_per_project",
            ),
            models.UniqueConstraint(
                fields=["workspace", "direct_key"],
                condition=Q(direct_key__isnull=False, deleted_at__isnull=True),
                name="chat_one_direct_per_pair",
            ),
        ]


class ChatParticipant(BaseModel):
    conversation = models.ForeignKey(ChatConversation, related_name="participants", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="chat_participations", on_delete=models.CASCADE)
    last_read_at = models.DateTimeField(null=True, blank=True)
    muted = models.BooleanField(default=False)
    joined_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "chat_participants"
        ordering = ("joined_at", "created_at")
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "user"],
                condition=Q(deleted_at__isnull=True),
                name="chat_one_participant_row",
            )
        ]


class ChatMessage(BaseModel):
    conversation = models.ForeignKey(ChatConversation, related_name="messages", on_delete=models.CASCADE)
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="chat_messages", on_delete=models.CASCADE)
    body_html = models.TextField(blank=True, default="")
    body_stripped = models.TextField(blank=True, default="")
    # chosen by the browser, so a resend is recognised
    client_id = models.UUIDField()
    edited_at = models.DateTimeField(null=True, blank=True)
    # "deleted" for readers: the row stays and its text is cleared
    removed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "chat_messages"
        ordering = ("created_at", "id")
        indexes = [models.Index(fields=["conversation", "created_at", "id"], name="chat_message_page_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["conversation", "sender", "client_id"],
                condition=Q(deleted_at__isnull=True),
                name="chat_message_sent_once",
            )
        ]


class ChatNotification(BaseModel):
    class Kind(models.TextChoices):
        MENTION = "mention"
        MESSAGE = "message"
        INVITE = "invite"

    receiver = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="chat_notifications", on_delete=models.CASCADE)
    conversation = models.ForeignKey(ChatConversation, related_name="notifications", on_delete=models.CASCADE)
    message = models.ForeignKey(
        ChatMessage, related_name="notifications", on_delete=models.CASCADE, null=True, blank=True
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="chat_notifications_sent", on_delete=models.SET_NULL, null=True
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    read_at = models.DateTimeField(null=True, blank=True)
    # moves when later messages are folded into the same unread row
    happened_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "chat_notifications"
        ordering = ("-happened_at",)
        indexes = [models.Index(fields=["receiver", "conversation", "read_at"], name="chat_notif_unread_idx")]


class ChatAttachment(BaseModel):
    """A file of a conversation. Not a ``FileAsset``: those are readable by the whole workspace."""

    conversation = models.ForeignKey(ChatConversation, related_name="attachments", on_delete=models.CASCADE)
    # empty until the message that carries it is sent
    message = models.ForeignKey(
        ChatMessage, related_name="attachments", on_delete=models.CASCADE, null=True, blank=True
    )
    uploader = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="chat_files", on_delete=models.CASCADE)
    file_key = models.CharField(max_length=200)
    name = models.CharField(max_length=200)
    size = models.PositiveIntegerField()
    content_type = models.CharField(max_length=100)

    class Meta:
        db_table = "chat_attachments"
        ordering = ("created_at", "id")
