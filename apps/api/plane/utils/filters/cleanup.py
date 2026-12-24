# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from typing import Any, Dict, Iterable, Optional, Tuple

LOGICAL_OPERATORS = ("and", "or", "not")


def _remove_from_value(value: Any, removed: set) -> Tuple[Any, bool]:
    """Drop removed ids from a leaf value (list or comma separated string)."""
    if isinstance(value, list):
        kept = [v for v in value if str(v) not in removed]
        return kept, len(kept) != len(value)
    if isinstance(value, str):
        parts = [part.strip() for part in value.split(",")]
        kept = [part for part in parts if part and part not in removed]
        return ",".join(kept), len(kept) != len([part for part in parts if part])
    if value is not None and str(value) in removed:
        return None, True
    return value, False


def _is_empty(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _clean_node(node: Any, field: str, removed: set) -> Tuple[Optional[Dict[str, Any]], bool]:
    if not isinstance(node, dict):
        return node, False

    cleaned: Dict[str, Any] = {}
    changed = False
    for key, value in node.items():
        if key in ("and", "or"):
            children = []
            for child in value if isinstance(value, list) else []:
                new_child, child_changed = _clean_node(child, field, removed)
                changed = changed or child_changed
                if new_child:
                    children.append(new_child)
            if not isinstance(value, list):
                cleaned[key] = value
            elif children:
                cleaned[key] = children
            else:
                changed = True
        elif key == "not":
            new_child, child_changed = _clean_node(value, field, removed)
            changed = changed or child_changed
            if new_child:
                cleaned[key] = new_child
        elif key == field or key.startswith(f"{field}__"):
            new_value, value_changed = _remove_from_value(value, removed)
            changed = changed or value_changed
            if value_changed and _is_empty(new_value):
                continue
            cleaned[key] = new_value
        else:
            cleaned[key] = value

    return (cleaned or None), changed


def remove_values_from_rich_filters(
    rich_filters: Any, field: str, values: Iterable[Any]
) -> Tuple[Dict[str, Any], bool]:
    """
    Remove ``values`` from every ``field`` condition (``field``, ``field__in``,
    ``field__exact``, ...) of a rich filter tree.

    Conditions left without a value are dropped, and so are the ``and`` / ``or``
    / ``not`` groups that end up empty. Returns the cleaned filters and whether
    anything changed.
    """
    removed = {str(value) for value in values}
    if not isinstance(rich_filters, dict) or not removed:
        return rich_filters, False
    cleaned, changed = _clean_node(rich_filters, field, removed)
    return (cleaned or {}), changed
