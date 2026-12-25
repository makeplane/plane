# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The assistant's conversations. They are private to their user and deleted for real."""

# Python imports
import uuid

# Django imports
from django.conf import settings
from django.db import models


class AIConversation(models.Model):
    class State(models.TextChoices):
        IDLE = "idle"
        RUNNING = "running"
        AWAITING = "awaiting"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("db.Workspace", on_delete=models.CASCADE, related_name="+")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    title = models.CharField(max_length=120, blank=True, default="")
    state = models.CharField(max_length=8, choices=State.choices, default=State.IDLE)
    # why the last turn failed: a code the client translates, and when a quota opens again
    error = models.CharField(max_length=32, blank=True, default="")
    retry_at = models.DateTimeField(null=True, blank=True)
    # the model the user chose; empty means the platform picks
    model = models.ForeignKey("db.AIModel", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")

    class Mode(models.TextChoices):
        ASK = "ask"  # every change waits for the user
        AUTO = "auto"  # changes run at once
        PLAN = "plan"  # nothing is changed

    mode = models.CharField(max_length=4, choices=Mode.choices, default=Mode.ASK)
    # what the chat has used, as the services reported it
    tokens_in = models.PositiveBigIntegerField(default=0)
    tokens_out = models.PositiveBigIntegerField(default=0)
    # how full the window was on the latest call, its size, and the model that answered
    context_tokens = models.PositiveIntegerField(default=0)
    context_limit = models.PositiveIntegerField(default=0)
    answered_by = models.CharField(max_length=120, blank=True, default="")
    # older messages, summarised; messages up to summary_upto are no longer sent as they are
    summary = models.TextField(blank=True, default="")
    summary_upto = models.BigIntegerField(default=0)
    compactions = models.PositiveIntegerField(default=0)
    # skills the user chose for this chat
    skills = models.JSONField(default=list, blank=True)
    # something from the web is in this chat, so changes are asked about whatever the mode
    web_used = models.BooleanField(default=False)
    # the checklist of the task at hand: [{text, status}]
    plan = models.JSONField(default=list, blank=True)
    # tool domains opened by the model, newest last
    domains = models.JSONField(default=list, blank=True)
    # what the client says is on screen; only ever a hint
    context = models.JSONField(default=dict, blank=True)
    model_calls = models.PositiveSmallIntegerField(default=0)
    turn_started_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ai_conversations"
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["workspace", "user", "-updated_at"], name="ai_conv_owner_idx")]


class AIMessage(models.Model):
    class Role(models.TextChoices):
        USER = "user"
        ASSISTANT = "assistant"
        TOOL = "tool"

    id = models.BigAutoField(primary_key=True)
    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=9, choices=Role.choices)
    content = models.TextField(blank=True, default="")
    tool_calls = models.JSONField(null=True, blank=True)
    tool_call_id = models.CharField(max_length=128, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ai_messages"
        ordering = ["id"]


class AIAction(models.Model):
    """A change the model asked for. Nothing happens until its user approves it."""

    class State(models.TextChoices):
        PENDING = "pending"
        EXECUTING = "executing"
        DONE = "done"
        FAILED = "failed"
        REJECTED = "rejected"
        EXPIRED = "expired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE, related_name="actions")
    message = models.ForeignKey(AIMessage, on_delete=models.CASCADE, related_name="actions")
    call_id = models.CharField(max_length=128)
    tool = models.CharField(max_length=64)
    arguments = models.JSONField(default=dict)
    # what the card shows, built by the server from real data
    preview = models.JSONField(default=dict)
    state = models.CharField(max_length=9, choices=State.choices, default=State.PENDING)
    result = models.JSONField(null=True, blank=True)
    expires_at = models.DateTimeField()
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ai_actions"
        ordering = ["created_at"]


class AIChatMemory(models.Model):
    """What the assistant noted so as not to forget it; sent on every call of its chat."""

    id = models.BigAutoField(primary_key=True)
    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE, related_name="memories")
    text = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ai_chat_memories"
        ordering = ["id"]
