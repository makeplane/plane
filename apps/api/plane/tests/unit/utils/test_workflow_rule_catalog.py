# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The blocks a workflow rule is made of, and which combinations make sense."""

import pytest

from plane.utils.workflow_rules.catalog import BUILTIN_RULES, validate_rule


def _rule(**overrides):
    rule = {
        "name": "Late work",
        "trigger": "work_item.overdue",
        "trigger_config": {"from_hours": 24, "to_hours": 72},
        "conditions": [],
        "actions": [{"type": "notify", "config": {"recipients": ["assignees"], "channels": ["in_app"]}}],
    }
    rule.update(overrides)
    return rule


@pytest.mark.unit
@pytest.mark.parametrize("builtin", BUILTIN_RULES, ids=lambda rule: rule["code"])
def test_every_builtin_rule_is_valid(builtin):
    cleaned = validate_rule(builtin)

    assert cleaned["trigger"] == builtin["trigger"]
    assert cleaned["actions"] == builtin["actions"]


@pytest.mark.unit
def test_builtin_codes():
    assert [rule["code"] for rule in BUILTIN_RULES] == ["overdue_24_72", "overdue_72", "duplicate_done"]


@pytest.mark.unit
def test_an_open_ended_range_is_stored_as_null():
    cleaned = validate_rule(_rule(trigger_config={"from_hours": 72}))

    assert cleaned["trigger_config"] == {"from_hours": 72, "to_hours": None}


@pytest.mark.unit
@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "  "},
        {"trigger": "work_item.created", "trigger_config": {}},
        {"trigger_config": {"from_hours": 0, "to_hours": 10}},
        {"trigger_config": {"from_hours": 72, "to_hours": 72}},
        {"trigger_config": {"from_hours": True}},
        {"trigger_config": {"from_hours": 24, "extra": 1}},
        {"trigger": "work_item.state_changed", "trigger_config": {"state_group": "triage"}},
        {"conditions": [{"type": "label", "config": {}}]},
        {"conditions": [{"type": "priority", "config": {"priorities": []}}]},
        {"conditions": [{"type": "single_duplicate", "config": {}}] * 2},
        {"actions": []},
        {"actions": [{"type": "delete_work_item", "config": {}}]},
        {"actions": [{"type": "notify", "config": {"recipients": [], "channels": ["in_app"]}}]},
        {"actions": [{"type": "notify", "config": {"recipients": ["assignees"], "channels": []}}]},
        {"actions": [{"type": "notify", "config": {"recipients": ["everyone"], "channels": ["in_app"]}}]},
        {"actions": [{"type": "notify", "config": {"recipients": ["assignees"], "channels": ["email"]}}]},
        # completing the duplicate only means something when a work item was completed
        {"actions": [{"type": "complete_duplicate", "config": {}}]},
        {
            "trigger": "work_item.state_changed",
            "trigger_config": {"state_group": "cancelled"},
            "actions": [{"type": "complete_duplicate", "config": {}}],
        },
    ],
)
def test_nonsense_is_refused(overrides):
    with pytest.raises(ValueError):
        validate_rule(_rule(**overrides))
