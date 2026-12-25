# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The checklist a chat works through: the model writes it and ticks it, the user watches."""

# Module imports
from plane.assistant.gateway import ToolError
from plane.billing.services.entitlements import has_feature
from plane.db.models import AIConversation

FLAG = "ai_assistant_plan"
NAME = "update_plan"
MAX_STEPS = 15
MAX_STEP_TEXT = 200
STATUSES = ["pending", "in_progress", "done"]
# a turn that works through a plan needs more calls than a question
MODEL_CALLS = 20

RULE = (
    f"For a request that takes two or more steps, first record them with {NAME}, then keep it current: mark a step "
    "in_progress when you start it and done only once it really happened (a change still waiting for approval is "
    "not done). Send the update in the same reply as your other tool calls, and go on to the next step."
)

SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": "Write or update the checklist of this task, which the user sees. Send every step each time.",
        "parameters": {
            "type": "object",
            "properties": {
                "steps": {
                    "type": "array",
                    "maxItems": MAX_STEPS,
                    "items": {
                        "type": "object",
                        "properties": {"text": {"type": "string"}, "status": {"type": "string", "enum": STATUSES}},
                        "required": ["text", "status"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["steps"],
            "additionalProperties": False,
        },
    },
}


def available(workspace) -> bool:
    return has_feature(workspace, FLAG)


def update(conversation, steps) -> dict:
    if not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise ToolError(f"Give the steps as a list of up to {MAX_STEPS}.")
    cleaned = []
    for step in steps:
        text = " ".join(str(step.get("text") or "").split())[:MAX_STEP_TEXT] if isinstance(step, dict) else ""
        if not text or step.get("status") not in STATUSES:
            raise ToolError("Every step needs a text and a status of pending, in_progress or done.")
        cleaned.append({"text": text, "status": step["status"]})
    conversation.plan = cleaned
    AIConversation.objects.filter(pk=conversation.pk).update(plan=cleaned)
    return {"saved": True}


def finished(steps: list) -> bool:
    return bool(steps) and all(step["status"] == "done" for step in steps)


def prompt(steps: list) -> str:
    listing = "\n".join(f"{number}. [{step['status']}] {step['text']}" for number, step in enumerate(steps, 1))
    return f"## Checklist of the current task\n{listing}"
