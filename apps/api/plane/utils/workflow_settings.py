# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Workflow automation catalog, validation and the resolver.

The effective value of a key is the workspace override, else the instance default, else the catalog default.
"""

from dataclasses import dataclass
from typing import Any, Optional

from plane.db.models import WorkflowSetting

AUTO_CLOSE_MAX_MONTHS = 12


@dataclass(frozen=True)
class AutomationSpec:
    key: str
    default: Any
    configurable: bool
    flag_code: Optional[str]


AUTOMATIONS: dict[str, AutomationSpec] = {
    "state_rollup": AutomationSpec("state_rollup", {"enabled": True}, True, "auto_state_rollup"),
    "auto_close": AutomationSpec("auto_close", 0, True, None),
    "blocked_gate": AutomationSpec("blocked_gate", True, False, None),
}


def validate_value(key: str, value: Any) -> Any:
    """Return the value to store, or raise ValueError for an unknown, read-only or out-of-range value."""
    spec = AUTOMATIONS.get(key)
    if spec is None:
        raise ValueError(f"unknown workflow setting: {key}")
    if not spec.configurable:
        raise ValueError(f"{key} is read-only")
    if key == "auto_close":
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= AUTO_CLOSE_MAX_MONTHS:
            raise ValueError(f"auto_close must be a whole number of months from 0 to {AUTO_CLOSE_MAX_MONTHS}")
        return value
    if key == "state_rollup":
        if not isinstance(value, dict) or set(value) != {"enabled"} or not isinstance(value["enabled"], bool):
            raise ValueError('state_rollup must be {"enabled": true|false}')
        return {"enabled": value["enabled"]}
    raise ValueError(f"no rule for {key}")


def _row(workspace, key: str):
    if workspace is None:
        return WorkflowSetting.objects.filter(workspace__isnull=True, key=key).first()
    return WorkflowSetting.objects.filter(workspace=workspace, key=key).first()


def setting_source(workspace, key: str) -> str:
    """Where the effective value comes from: "workspace", "instance" or "default"."""
    if key not in AUTOMATIONS:
        raise ValueError(f"unknown workflow setting: {key}")
    if workspace is not None and _row(workspace, key) is not None:
        return "workspace"
    if _row(None, key) is not None:
        return "instance"
    return "default"


def effective_setting(workspace, key: str) -> Any:
    """The value the automation uses for ``workspace``: override, then instance default, then catalog default."""
    if key not in AUTOMATIONS:
        raise ValueError(f"unknown workflow setting: {key}")
    if workspace is not None:
        row = _row(workspace, key)
        if row is not None:
            return row.value
    row = _row(None, key)
    if row is not None:
        return row.value
    return AUTOMATIONS[key].default


def set_instance_default(key: str, value: Any, actor) -> WorkflowSetting:
    value = validate_value(key, value)
    row, _ = WorkflowSetting.objects.update_or_create(
        workspace=None, key=key, defaults={"value": value, "updated_by": actor}
    )
    return row


def set_workspace_override(workspace, key: str, value: Any, actor) -> WorkflowSetting:
    value = validate_value(key, value)
    row, _ = WorkflowSetting.objects.update_or_create(
        workspace=workspace, key=key, defaults={"value": value, "updated_by": actor}
    )
    return row
