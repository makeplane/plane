# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""If an action accepts a cursor, it must hand one back.

Seven resources took a `cursor` parameter and returned `response.results` -- the
bare page, with the pagination envelope discarded. A caller could pass a cursor
but had no way to ever learn a valid value, and a truncated first page was
indistinguishable from a complete one.

This is written as a surface-wide invariant rather than seven per-module tests,
so a resource added later is covered without anyone remembering to.
"""

from __future__ import annotations

import pytest

from plane_mcp.tools.registry import RESOURCES

from ._samples import NEEDS_FIXTURE, call_args

NEXT = "CURSOR-NEXT"


PAGE = {
    "results": [{"id": "rec-1"}, {"id": "rec-2"}],
    "total_count": 7,
    "count": 2,
    "next_cursor": NEXT,
    "prev_cursor": "CURSOR-PREV",
    "next_page_results": True,
    "prev_page_results": False,
}


def _paginated_actions():
    for mod in RESOURCES:
        for action in mod.ACTIONS:
            if "cursor" not in action.optional:
                continue
            if (mod.NAME, action.name) in NEEDS_FIXTURE:
                continue
            yield pytest.param(mod, action, id=f"{mod.NAME}.{action.name}")


@pytest.mark.parametrize(("mod", "action"), list(_paginated_actions()))
def test_a_cursor_accepting_action_returns_a_cursor(mod, action, registered, spy, request):
    spy.default = dict(PAGE)
    tool = registered[mod.NAME]

    result = tool.fn(**call_args(mod, action, tool))

    assert not (isinstance(result, str) and result.startswith("Error:")), result
    assert isinstance(result, dict) and result.get("next_cursor") == NEXT, (
        f"{mod.NAME}.{action.name} accepts `cursor` but its result exposes no next_cursor "
        f"-- a caller can page in but never page on. Got {type(result).__name__}."
    )
