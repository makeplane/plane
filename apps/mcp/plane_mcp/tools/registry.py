# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The advertised catalogue: which resources exist, and in what order.

Listing them explicitly costs one line per resource and buys a catalogue that is
reviewable in a diff, stable under file renames, and inert in the presence of a
stray module.
"""

from __future__ import annotations

from types import ModuleType

from plane_mcp.tools import (
    cycle,
    intake,
    label,
    member,
    module,
    project,
    state,
    sticky,
    workitem,
    workitem_activity,
    workitem_attachment,
    workitem_comment,
    workitem_link,
    workitem_relation,
    workspace,
)

RESOURCES: tuple[ModuleType, ...] = (
    cycle,
    intake,
    label,
    member,
    module,
    project,
    state,
    sticky,
    workitem,
    workitem_activity,
    workitem_attachment,
    workitem_comment,
    workitem_link,
    workitem_relation,
    workspace,
)


def action_arguments() -> dict[str, dict[str, frozenset[str]]]:
    """Tool name -> action name -> the arguments that action accepts."""
    return {mod.NAME: {a.name: frozenset(a.requires) | frozenset(a.optional) for a in mod.ACTIONS} for mod in RESOURCES}
