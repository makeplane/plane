# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What a user does with a conversation: send, approve, reject. Each is safe to repeat."""

# Django imports
from django.db import transaction
from django.utils import timezone

# Module imports
from plane.ai import access
from plane.assistant import agent, plan, skills, tools
from plane.assistant.gateway import ToolError
from plane.billing.services.entitlements import has_feature
from plane.db.models import AIAction, AIConversation, AIMessage

FLAG = "ai_assistant"
MAX_MESSAGE = 4000
MAX_RUNNING = 3
CONTEXT_KEYS = ("project_id", "work_item")


class Refused(Exception):
    def __init__(self, code: str, status: int):
        super().__init__(code)
        self.code = code
        self.status = status


def enabled(workspace) -> bool:
    return has_feature(workspace, FLAG)


def configured(workspace, user) -> bool:
    return access.available(workspace, user).filter(supports_tools=True).exists()


def _chosen(conversation, model_id):
    """The model for this message: one the user may use and that can call tools, or None for any."""
    if not model_id:
        return None
    model = access.pick(conversation.workspace, conversation.user, model_id)
    if model is None or not model.supports_tools:
        raise Refused("model_not_allowed", 403)
    return model


def recover(conversation) -> None:
    """A turn whose worker died would otherwise stay running for ever."""
    lost = timezone.now() - agent.TURN_LIFE
    AIConversation.objects.filter(pk=conversation.pk, state="running", turn_started_at__lt=lost).update(
        state="failed", error="internal"
    )
    for action in conversation.actions.filter(state="executing", decided_at__lt=lost):
        result = {"error": "It is not known whether this was done; check before trying again."}
        if AIAction.objects.filter(pk=action.pk, state="executing").update(state="failed", result=result):
            agent.tool_message(conversation, action.call_id, result)


def enqueue(conversation) -> None:
    from plane.bgtasks.assistant_task import run_assistant_turn

    transaction.on_commit(lambda: run_assistant_turn.delay(str(conversation.pk)))


def _clean_context(context) -> dict:
    if not isinstance(context, dict):
        return {}
    out = {}
    project = str(context.get("project_id") or "")
    try:
        out["project_id"] = tools._uuid(project, "project_id") if project else ""
    except ToolError:
        out["project_id"] = ""
    out["work_item"] = tools.parse_key(context.get("work_item"))
    return {key: out[key] for key in CONTEXT_KEYS if out.get(key)}


def _close_action(action, state: str, result: dict) -> bool:
    """Moves a pending action to its end and tells the model. False if someone else already did."""
    moved = AIAction.objects.filter(pk=action.pk, state="pending").update(
        state=state, result=result, decided_at=timezone.now()
    )
    if moved:
        agent.tool_message(action.conversation, action.call_id, result)
    return bool(moved)


def expire_actions(conversation) -> None:
    """Expired cards close; when nothing is left to decide the conversation is free again."""
    for action in conversation.actions.filter(state="pending", expires_at__lte=timezone.now()):
        _close_action(action, "expired", {"error": "The user did not decide in time; nothing changed."})
    if conversation.state == "awaiting" and not conversation.actions.filter(state__in=["pending", "executing"]):
        AIConversation.objects.filter(pk=conversation.pk, state="awaiting").update(state="idle")
        conversation.state = "idle"


def modes(workspace) -> list:
    return ["ask", "auto", "plan"] if agent.may_auto(workspace) else ["ask", "plan"]


def send(conversation, text: str, context, model_id=None, mode=None, chosen=None) -> None:
    text = str(text or "").strip()
    if not text:
        raise Refused("empty_message", 400)
    if len(text) > MAX_MESSAGE:
        raise Refused("message_too_long", 400)
    if not configured(conversation.workspace, conversation.user):
        raise Refused("not_configured", 409)
    model = _chosen(conversation, model_id)
    mode = mode or "ask"
    if mode not in modes(conversation.workspace):
        raise Refused("mode_not_allowed", 403)
    chosen = skills.pick(conversation.workspace, conversation.user, chosen or [])
    if chosen is None:
        raise Refused("skill_not_allowed", 403)
    with transaction.atomic():
        conversation = AIConversation.objects.select_for_update().get(pk=conversation.pk)
        recover(conversation)
        conversation.refresh_from_db()
        if conversation.state == "running" or conversation.actions.filter(state="executing").exists():
            raise Refused("still_answering", 409)
        running = AIConversation.objects.filter(
            user=conversation.user, state="running", turn_started_at__gte=timezone.now() - agent.TURN_LIFE
        )
        if running.count() >= MAX_RUNNING:
            raise Refused("too_many_running", 429)
        # writing something else instead of deciding means no
        for action in conversation.actions.filter(state="pending"):
            _close_action(action, "rejected", {"error": "The user did not approve it; nothing changed."})
        AIMessage.objects.create(conversation=conversation, role="user", content=text)
        conversation.title = conversation.title or text[:80]
        conversation.context = _clean_context(context)
        conversation.model = model
        conversation.mode = mode
        conversation.skills = chosen
        # a finished checklist belongs to the earlier task; an unfinished one is carried on
        if plan.finished(conversation.plan):
            conversation.plan = []
        conversation.state = "running"
        conversation.error = ""
        conversation.retry_at = None
        conversation.model_calls = 0
        conversation.turn_started_at = timezone.now()
        conversation.save()
        enqueue(conversation)


def _resume(conversation) -> None:
    """Once every card is decided the model hears the outcome."""
    with transaction.atomic():
        row = AIConversation.objects.select_for_update().get(pk=conversation.pk)
        if row.state != "awaiting" or row.actions.filter(state__in=["pending", "executing"]).exists():
            return
        row.state = "running"
        row.turn_started_at = timezone.now()
        row.save(update_fields=["state", "turn_started_at", "updated_at"])
        enqueue(row)


def reject(action) -> None:
    if action.conversation.state == "running":
        raise Refused("still_answering", 409)
    if not _close_action(action, "rejected", {"error": "The user rejected it; nothing changed."}):
        raise Refused("already_decided", 409)
    _resume(action.conversation)


def approve(action) -> None:
    """Runs the stored arguments, once, with the permissions the user has now."""
    conversation = action.conversation
    # cards are decided once the turn has stopped, so that the outcome reaches the model
    if conversation.state == "running":
        raise Refused("still_answering", 409)
    if action.state == "pending" and action.expires_at <= timezone.now():
        expire_actions(conversation)
        raise Refused("expired", 409)
    claimed = AIAction.objects.filter(pk=action.pk, state="pending", expires_at__gt=timezone.now()).update(
        state="executing", decided_at=timezone.now()
    )
    if not claimed:
        raise Refused("already_decided", 409)
    tool = tools.TOOLS.get(action.tool)
    try:
        ctx = tools.context_for(conversation.user, conversation.workspace)
        if tool is None or not tools.allowed(tool, ctx.role):
            raise ToolError("You do not have permission to do this.")
        worked, result = agent.execute(ctx, tool, action.arguments)
    except ToolError as error:
        worked, result = False, {"error": str(error)}
    AIAction.objects.filter(pk=action.pk).update(state="done" if worked else "failed", result=result)
    agent.tool_message(conversation, action.call_id, result)
    _resume(conversation)
