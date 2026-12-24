# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A guard must name what is absent, and only what is absent.

Guards were written as a shared condition over several parameters:

    if not name or not owned_by:
        return missing(action, "name", "owned_by")

Supply `name`, omit `owned_by`, and the error blames both. The model then
re-sends a parameter it already had, and the round trip teaches it nothing. The
error string is the self-correction channel, so its precision is the feature.
"""

from __future__ import annotations

import inspect

import pytest

from plane_mcp.tools.registry import RESOURCES

from ._samples import CONDITIONAL, NEEDS_FIXTURE, _value


def _cases():
    for mod in RESOURCES:
        for action in mod.ACTIONS:
            if (mod.NAME, action.name) in NEEDS_FIXTURE or len(action.requires) < 2:
                continue
            for omitted in action.requires:
                yield pytest.param(mod, action, omitted, id=f"{mod.NAME}.{action.name}-without-{omitted}")


@pytest.mark.parametrize(("mod", "action", "omitted"), list(_cases()))
def test_a_guard_names_only_the_absent_parameter(mod, action, omitted, registered, spy):
    tool = registered[mod.NAME]
    signature = inspect.signature(tool.fn)

    args = {"action": action.name} if "action" in signature.parameters else {}
    for param in action.requires:
        if param != omitted:
            args[param] = _value(mod.NAME, param, signature.parameters[param].annotation)
    args.update({k: v for k, v in CONDITIONAL.get((mod.NAME, action.name), {}).items() if k != omitted})

    result = tool.fn(**args)

    assert isinstance(result, str) and result.startswith("Error:"), (
        f"declared required {omitted!r} was not guarded; the call proceeded to {spy.sent}"
    )

    named = _named_parameters(result)
    assert omitted in named, f"error does not name the missing {omitted!r}: {result}"

    supplied = {p for p in action.requires if p != omitted}
    blamed = sorted(supplied & named)
    assert not blamed, f"error blames {blamed}, which were supplied: {result}"


def _named_parameters(error: str) -> set[str]:
    """The parameters a `missing()` error lists.

    Parsed rather than substring-matched: `cycle_id` occurs inside
    `new_cycle_id`, and `value` inside the action name `set_value`, so `in`
    reports parameters the message never mentioned.
    """
    _, _, listed = error.partition(" requires: ")
    return {part.strip() for part in listed.rstrip(".").split(",") if part.strip()}
