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


def test_project_list_bounds_its_own_page(registered, spy):
    """Unbounded, Plane returns every project: 265 of them overflowed a caller's context."""
    from plane_mcp.tools.project import DEFAULT_PER_PAGE

    registered["project"].fn(action="list")

    call = spy.only()
    assert call.path == "workspaces/acme/projects-lite/"
    assert call.params["per_page"] == DEFAULT_PER_PAGE, "an unbounded project list can exhaust the caller"


def test_an_explicit_page_size_still_wins(registered, spy):
    registered["project"].fn(action="list", per_page=5)

    assert spy.only().params["per_page"] == 5


def test_the_member_pages_are_bounded_too(registered, spy):
    from plane_mcp.tools.member import DEFAULT_PER_PAGE

    registered["member"].fn(action="list_workspace")

    call = spy.only()
    assert call.path == "workspaces/acme/members-lite/"
    assert call.params["per_page"] == DEFAULT_PER_PAGE


def test_the_cursor_a_caller_sends_reaches_plane(registered, spy):
    registered["workitem"].fn(action="list", project_id="p", cursor="c-1")

    call = spy.only()
    assert call.path == "workspaces/acme/projects/p/work-items/"
    assert call.params["cursor"] == "c-1"


def test_a_raw_route_page_keeps_its_envelope(registered, spy):
    """The page is the JSON Plane sent, so every field of its envelope survives."""
    spy.on(
        "GET",
        "activities",
        {
            "results": [{"id": "a-1"}],
            "total_count": 9,
            "count": 1,
            "next_cursor": NEXT,
            "prev_cursor": None,
            "next_page_results": True,
            "prev_page_results": False,
        },
    )

    result = registered["workitem_activity"].fn(action="list", project_id="p", workitem_id="w")

    assert result["next_cursor"] == NEXT
    assert result["total_count"] == 9
    assert result["next_page_results"] is True


def test_a_response_with_no_envelope_is_refused_not_defaulted(registered, spy):
    """A null next_cursor reads as "last page", which would be a lie."""
    spy.on("GET", "activities", {"results": [{"id": "a-1"}]})

    with pytest.raises(TypeError, match="cannot be enveloped"):
        registered["workitem_activity"].fn(action="list", project_id="p", workitem_id="w")


@pytest.mark.parametrize(("tool", "route"), [("workitem_comment", "comments"), ("workitem_link", "links")])
def test_a_comment_or_link_page_is_handed_back_whole(tool, route, registered, spy):
    """These two answer Plane's page as it came, counts included, not the trimmed envelope."""
    page = {**PAGE, "total_pages": 3, "total_results": 41}
    spy.on("GET", rf"/{route}/$", page)

    assert registered[tool].fn(action="list", project_id="p", workitem_id="w") == page
