# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The blocks a rule is made of, their settings and the rules that ship with the product.

No model imports: the seed migration reads ``BUILTIN_RULES`` from here.
"""

TRIGGER_OVERDUE = "work_item.overdue"
TRIGGER_STATE_CHANGED = "work_item.state_changed"

CONDITION_PRIORITY = "priority"
CONDITION_SINGLE_DUPLICATE = "single_duplicate"

ACTION_NOTIFY = "notify"
ACTION_COMPLETE_DUPLICATE = "complete_duplicate"

STATE_GROUPS = ("backlog", "unstarted", "started", "completed", "cancelled")
PRIORITIES = ("urgent", "high", "medium", "low", "none")
RECIPIENTS = ("assignees", "project_managers", "workspace_admins")
CHANNELS = ("in_app", "sms", "bale")

# a year; a longer wait is not a reminder any more
MAX_HOURS = 8760
MAX_NAME_LENGTH = 255


def _config(value, allowed: tuple, label: str) -> dict:
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ValueError(f"{label} accepts only: {', '.join(allowed) or 'no settings'}")
    return value


def _choices(value, allowed: tuple, label: str) -> list:
    if not isinstance(value, list) or not value or any(item not in allowed for item in value):
        raise ValueError(f"{label} must be one or more of: {', '.join(allowed)}")
    return [item for item in allowed if item in value]


def _hours(value, label: str) -> int:
    # bool is a subclass of int; true is not a number of hours
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= MAX_HOURS:
        raise ValueError(f"{label} must be a whole number of hours from 1 to {MAX_HOURS}")
    return value


def _overdue(config) -> dict:
    config = _config(config, ("from_hours", "to_hours"), "the overdue trigger")
    from_hours = _hours(config.get("from_hours"), "from_hours")
    to_hours = config.get("to_hours")
    if to_hours is not None:
        to_hours = _hours(to_hours, "to_hours")
        if to_hours <= from_hours:
            raise ValueError("to_hours must be greater than from_hours")
    return {"from_hours": from_hours, "to_hours": to_hours}


def _state_changed(config) -> dict:
    config = _config(config, ("state_group",), "the state change trigger")
    if config.get("state_group") not in STATE_GROUPS:
        raise ValueError(f"state_group must be one of: {', '.join(STATE_GROUPS)}")
    return {"state_group": config["state_group"]}


def _priority(config) -> dict:
    config = _config(config, ("priorities",), "the priority condition")
    return {"priorities": _choices(config.get("priorities"), PRIORITIES, "priorities")}


def _notify(config) -> dict:
    config = _config(config, ("recipients", "channels"), "the notify action")
    return {
        "recipients": _choices(config.get("recipients"), RECIPIENTS, "recipients"),
        "channels": _choices(config.get("channels"), CHANNELS, "channels"),
    }


def _nothing(config) -> dict:
    return _config(config, (), "this block")


TRIGGERS = {TRIGGER_OVERDUE: _overdue, TRIGGER_STATE_CHANGED: _state_changed}
CONDITIONS = {CONDITION_PRIORITY: _priority, CONDITION_SINGLE_DUPLICATE: _nothing}
ACTIONS = {ACTION_NOTIFY: _notify, ACTION_COMPLETE_DUPLICATE: _nothing}


def _blocks(value, catalogue: dict, label: str) -> list:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list")
    cleaned = []
    for block in value:
        if not isinstance(block, dict) or block.get("type") not in catalogue:
            raise ValueError(f"unknown {label} block")
        if any(block["type"] == other["type"] for other in cleaned):
            raise ValueError(f"{block['type']} is listed twice")
        cleaned.append({"type": block["type"], "config": catalogue[block["type"]](block.get("config", {}))})
    return cleaned


def validate_rule(data: dict) -> dict:
    """Return the rule in its stored shape, or raise ``ValueError`` saying what makes no sense."""
    name = str(data.get("name") or "").strip()
    if not name or len(name) > MAX_NAME_LENGTH:
        raise ValueError("a rule needs a name")

    trigger = data.get("trigger")
    if trigger not in TRIGGERS:
        raise ValueError("unknown trigger")
    trigger_config = TRIGGERS[trigger](data.get("trigger_config", {}))

    conditions = _blocks(data.get("conditions", []), CONDITIONS, "condition")
    actions = _blocks(data.get("actions", []), ACTIONS, "action")
    if not actions:
        raise ValueError("a rule needs at least one action")

    completes = trigger == TRIGGER_STATE_CHANGED and trigger_config["state_group"] == "completed"
    if not completes and any(action["type"] == ACTION_COMPLETE_DUPLICATE for action in actions):
        raise ValueError("completing the duplicate works only when a work item is completed")

    return {
        "name": name,
        "trigger": trigger,
        "trigger_config": trigger_config,
        "conditions": conditions,
        "actions": actions,
    }


def _notify_in_app(*recipients) -> dict:
    return {"type": ACTION_NOTIFY, "config": {"recipients": list(recipients), "channels": ["in_app"]}}


# Seeded switched off: an operator turns on what they want
BUILTIN_RULES = [
    {
        "code": "overdue_24_72",
        "name": "تأخیر ۲۴ تا ۷۲ ساعت",
        "trigger": TRIGGER_OVERDUE,
        "trigger_config": {"from_hours": 24, "to_hours": 72},
        "conditions": [],
        "actions": [_notify_in_app("assignees")],
    },
    {
        "code": "overdue_72",
        "name": "تأخیر بیش از ۷۲ ساعت",
        "trigger": TRIGGER_OVERDUE,
        "trigger_config": {"from_hours": 72, "to_hours": None},
        "conditions": [],
        "actions": [_notify_in_app("assignees", "project_managers")],
    },
    {
        "code": "duplicate_done",
        "name": "انجام‌شدن کارِ تکراری",
        "trigger": TRIGGER_STATE_CHANGED,
        "trigger_config": {"state_group": "completed"},
        "conditions": [{"type": CONDITION_SINGLE_DUPLICATE, "config": {}}],
        "actions": [{"type": ACTION_COMPLETE_DUPLICATE, "config": {}}],
    },
]
