# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Every action of every resource, executed against a stand-in for Plane's API.

The `spy` fixture is the real client with only the network replaced, so each test
sees the request a tool sends (method, path, query, JSON body) and answers it with
the JSON Plane would. A flat payload where the API wants a nested one, or a route
that does not exist, shows up here as a wrong request instead of failing late
against a real workspace.

It also pins the guard clauses: an action invoked with nothing must name what it
needs rather than reaching the network.
"""

from __future__ import annotations

import datetime
import inspect

import pytest

from plane_mcp.client import HttpError
from plane_mcp.coercion import coerce_arguments
from plane_mcp.toolkit.spec import action_names
from plane_mcp.tools.registry import RESOURCES

from ._samples import NEEDS_FIXTURE, call_args, cases

NAMES = [mod.NAME for mod in RESOURCES]

WORKITEMS = "workspaces/acme/projects/p/work-items/"
CYCLE = "workspaces/acme/projects/p/cycles/c/"


def pytest_generate_tests(metafunc):
    if {"mod", "action"} <= set(metafunc.fixturenames):
        metafunc.parametrize(("mod", "action"), list(cases(RESOURCES)))


def test_action_reaches_the_api(mod, action, registered, spy, request):
    """A fully-specified action must produce a real request."""
    if (mod.NAME, action.name) in NEEDS_FIXTURE:
        pytest.skip("needs populated remote state; covered by test_attachments.py")
    tool = registered[mod.NAME]
    result = tool.fn(**call_args(mod, action, tool))

    assert not (isinstance(result, str) and result.startswith("Error:")), (
        f"{mod.NAME}.{action.name} rejected its own declared required params: {result}"
    )
    assert spy.calls, f"{mod.NAME}.{action.name} sent no request"


def test_missing_required_params_are_reported(mod, action, registered, spy):
    """Called bare, an action names what it needs instead of hitting the API."""
    if not action.requires:
        pytest.skip("action has no required parameters")
    tool = registered[mod.NAME]
    signature = inspect.signature(tool.fn)
    args = {"action": action.name} if "action" in signature.parameters else {}

    result = tool.fn(**args)

    assert isinstance(result, str) and result.startswith("Error:"), (
        f"{mod.NAME}.{action.name} accepted a call with none of {action.requires} supplied"
    )
    assert not spy.calls, f"{mod.NAME}.{action.name} sent {spy.sent} despite missing params"


# Parameters where 0 is a real value, not "unset". Passing one through the
# sentinel helper silently drops it and the write looks like it succeeded.
MEANINGFUL_ZEROS = [
    ("label", dict(action="update", project_id="p", label_id="l", sort_order=0), "sort_order"),
    ("state", dict(action="update", project_id="p", state_id="s", sequence=0), "sequence"),
    ("project", dict(action="update", project_id="p", archive_in=0), "archive_in"),
    ("project", dict(action="update", project_id="p", close_in=0), "close_in"),
    ("workitem", dict(action="update", project_id="p", workitem_id="w", point=0), "point"),
    ("workitem", dict(action="update", project_id="p", workitem_id="w", sort_order=0), "sort_order"),
]


@pytest.mark.parametrize(
    ("tool_name", "args", "field"), MEANINGFUL_ZEROS, ids=lambda v: v if isinstance(v, str) else ""
)
def test_a_zero_that_means_something_reaches_the_api(tool_name, args, field, registered, spy):
    registered[tool_name].fn(**args)

    call = spy.only()
    assert call.method == "PATCH"
    assert field in call.data, f"{tool_name}.{args['action']} dropped {field}=0; it sent {call.data!r}"
    assert call.data[field] == 0, f"{tool_name}.{args['action']} sent {field}={call.data[field]!r}"


MEMBERSHIP_MUTATIONS = {
    ("cycle", "manage_workitems"),
    ("module", "manage_workitems"),
}


@pytest.mark.parametrize(("tool_name", "action_name"), sorted(MEMBERSHIP_MUTATIONS))
def test_a_membership_mutation_returns_nothing(tool_name, action_name, resource_modules, registered, spy):
    """Same verb, same answer -- and the note has to admit it."""
    mod = next(m for m in resource_modules if m.NAME == tool_name)
    action = next(a for a in mod.ACTIONS if a.name == action_name)
    tool = registered[tool_name]

    result = tool.fn(**call_args(mod, action, tool))

    assert result is None, (
        f"{tool_name}.{action_name} returned {type(result).__name__}; a membership mutation answers "
        "None so that one verb does not have three different shapes across the surface"
    )
    assert "returns nothing" in action.note, (
        f"{tool_name}.{action_name} returns None but its note does not say so, which is the model's "
        "only warning that it must call the list action to see the result"
    )


def test_action_literal_covers_every_declared_action(mod, action, registered):
    tool = registered[mod.NAME]
    enum = tool.parameters["properties"].get("action", {}).get("enum")
    if enum is None:
        assert len(mod.ACTIONS) == 1
        return
    assert action.name in enum
    assert tuple(enum) == action_names(mod.ACTIONS)


def test_an_unrecognised_priority_is_refused_not_dropped(registered, spy):
    """Dropping it created the item minus the field and reported success."""
    result = registered["workitem"].fn(action="create", project_id="p", name="x", priority="sooner-than-urgent")

    assert isinstance(result, str) and result.startswith("Error:"), result
    assert "priority" in result, result
    assert not spy.calls, "sent a request with an invalid priority"


def test_a_valid_priority_still_reaches_the_api(registered, spy):
    registered["workitem"].fn(action="create", project_id="p", name="x", priority="urgent")

    call = spy.only()
    assert str(call) == f"POST {WORKITEMS}"
    assert call.data == {"name": "x", "priority": "urgent"}


# --- work items: what this server's list does and does not do --------------------------


def test_listing_work_items_needs_a_project(registered, spy):
    result = registered["workitem"].fn(action="list")

    assert result == "Error: action 'list' requires: project_id."
    assert not spy.calls


@pytest.mark.parametrize("action", ["list", "retrieve", "retrieve_by_identifier", "search"])
def test_expand_outside_the_supported_set_is_refused(action, registered, spy):
    """The API can expand more, but this server offers four; refuse rather than answer a shape it does not describe."""
    result = registered["workitem"].fn(
        action=action,
        project_id="p",
        workitem_id="w",
        workitem_identifier="ENG-42",
        query="q",
        expand="assignees,parent,created_by",
    )

    assert result == "Error: expand does not take: parent, created_by. It takes: assignees, labels, state, project."
    assert not spy.calls


def test_expand_inside_the_supported_set_reaches_the_api(registered, spy):
    """Sent without the spaces: Plane matches each name exactly, so " labels" would expand nothing."""
    registered["workitem"].fn(action="list", project_id="p", expand="assignees, labels,state,project")

    call = spy.only()
    assert str(call) == f"GET {WORKITEMS}"
    assert call.params == {"expand": "assignees,labels,state,project", "per_page": 100}


@pytest.mark.parametrize(
    "given", [{"external_id": "ext-1"}, {"external_source": "github"}], ids=["id-only", "source-only"]
)
def test_an_external_id_needs_its_source_and_the_reverse(given, registered, spy):
    result = registered["workitem"].fn(action="list", project_id="p", **given)

    assert result == "Error: external_id and external_source must be given together."
    assert not spy.calls


def test_an_external_id_lookup_answers_a_one_item_page(registered, spy):
    """With both fields the API answers one work item, not a page."""
    item = {"id": "w-1", "name": "Imported"}
    spy.on("GET", r"projects/p-1/work-items/$", item)

    result = registered["workitem"].fn(action="list", project_id="p-1", external_id="ext-1", external_source="github")

    call = spy.only()
    assert str(call) == "GET workspaces/acme/projects/p-1/work-items/"
    assert call.params == {"external_id": "ext-1", "external_source": "github"}
    assert result == {
        "results": [item],
        "total_count": 1,
        "count": 1,
        "next_cursor": None,
        "prev_cursor": None,
        "next_page_results": False,
        "prev_page_results": False,
    }


def test_an_external_id_nothing_matches_is_an_empty_page(registered, spy):
    spy.on("GET", r"projects/p-1/work-items/$", {"error": "not found"}, status=404)

    result = registered["workitem"].fn(action="list", project_id="p-1", external_id="ext-1", external_source="github")

    assert result == {
        "results": [],
        "total_count": 0,
        "count": 0,
        "next_cursor": None,
        "prev_cursor": None,
        "next_page_results": False,
        "prev_page_results": False,
    }


def test_an_external_id_lookup_that_fails_for_another_reason_is_not_an_empty_page(registered, spy):
    """A 500 reported as "no such work item" would send the caller off to create a duplicate."""
    spy.on("GET", r"projects/p-1/work-items/$", {"error": "boom"}, status=500)

    with pytest.raises(HttpError):
        registered["workitem"].fn(action="list", project_id="p-1", external_id="ext-1", external_source="github")


def test_a_list_without_an_external_id_pages_the_list_route(registered, spy):
    registered["workitem"].fn(action="list", project_id="p-1", per_page=5, cursor="c-1", order_by="-created_at")

    call = spy.only()
    assert str(call) == "GET workspaces/acme/projects/p-1/work-items/"
    assert call.params == {"per_page": 5, "cursor": "c-1", "order_by": "-created_at"}


@pytest.mark.parametrize(
    ("identifier", "head", "sequence"), [("ENG-42", "ENG", 42), ("MY-PROJ-7", "MY-PROJ", 7)], ids=["plain", "hyphen"]
)
def test_a_work_item_identifier_splits_on_its_last_hyphen(identifier, head, sequence, registered, spy):
    registered["workitem"].fn(action="retrieve_by_identifier", workitem_identifier=identifier)

    assert str(spy.only()) == f"GET workspaces/acme/work-items/{head}-{sequence}/"


@pytest.mark.parametrize("identifier", ["ENG", "ENG-x", "-42"])
def test_a_malformed_work_item_identifier_is_refused(identifier, registered, spy):
    result = registered["workitem"].fn(action="retrieve_by_identifier", workitem_identifier=identifier)

    assert isinstance(result, str) and result.startswith("Error: invalid work item identifier")
    assert not spy.calls


# --- work item activity and relations ------------------------------------------------------


def test_activity_listing_reads_the_activities_route_and_keeps_the_envelope(registered, spy):
    spy.on(
        "GET",
        r"activities/$",
        {
            "results": [{"id": "a-1"}],
            "total_count": 1,
            "count": 1,
            "next_cursor": "c-2",
            "prev_cursor": "c-0",
            "next_page_results": True,
            "prev_page_results": False,
        },
    )

    result = registered["workitem_activity"].fn(
        action="list", project_id="p", workitem_id="w", cursor="c-1", per_page=10
    )

    call = spy.only()
    assert str(call) == f"GET {WORKITEMS}w/activities/"
    assert call.params == {"cursor": "c-1", "per_page": 10}
    assert result["next_cursor"] == "c-2"
    assert result["results"] == [{"id": "a-1"}]


def test_retrieving_an_activity_reads_its_own_route(registered, spy):
    spy.on("GET", r"activities/a-1/$", {"id": "a-1"})

    result = registered["workitem_activity"].fn(action="retrieve", project_id="p", workitem_id="w", activity_id="a-1")

    assert str(spy.only()) == f"GET {WORKITEMS}w/activities/a-1/"
    assert result == {"id": "a-1"}


def test_the_relation_tool_offers_only_list_and_create(registered):
    assert registered["workitem_relation"].parameters["properties"]["action"]["enum"] == ["list", "create"]


def test_listing_relations_reads_the_relations_route(registered, spy):
    spy.on("GET", r"relations/$", {"blocked_by": [{"project_id": "p", "issue_id": "w2"}]})

    result = registered["workitem_relation"].fn(action="list", project_id="p", workitem_id="w")

    assert str(spy.only()) == f"GET {WORKITEMS}w/relations/"
    assert result == {"blocked_by": [{"project_id": "p", "issue_id": "w2"}]}


@pytest.mark.parametrize(
    ("supplied", "expected"),
    [("w-1,w-2", ["w-1", "w-2"]), ('["w-1", "w-2"]', ["w-1", "w-2"]), ("w-1", ["w-1"]), (["w-1"], ["w-1"])],
    ids=["comma", "json", "single", "list"],
)
def test_related_work_item_ids_take_one_id_or_several(supplied, expected, registered, spy):
    registered["workitem_relation"].fn(
        action="create", project_id="p", workitem_id="w", relation_type="blocked_by", related_workitem_ids=supplied
    )

    call = spy.only()
    assert str(call) == f"POST {WORKITEMS}w/relations/"
    assert call.data == {"relation_type": "blocked_by", "issues": expected}


def test_a_relation_answers_with_what_the_api_returned(registered, spy):
    spy.on("POST", r"relations/$", [{"id": "r-1"}])

    result = registered["workitem_relation"].fn(
        action="create", project_id="p", workitem_id="w", relation_type="blocked_by", related_workitem_ids=["w-2"]
    )

    assert result == [{"id": "r-1"}]


def test_a_relation_answers_a_list_when_the_api_returned_nothing(registered, spy):
    spy.on("POST", r"relations/$", None)

    result = registered["workitem_relation"].fn(
        action="create", project_id="p", workitem_id="w", relation_type="blocked_by", related_workitem_ids=["w-2"]
    )

    assert result == []


def test_an_unknown_relation_type_is_refused_with_the_valid_ones(registered, spy):
    from plane_mcp.tools.workitem_relation import RELATION_TYPES

    result = registered["workitem_relation"].fn(
        action="create", project_id="p", workitem_id="w", relation_type="friends_with", related_workitem_ids=["w-2"]
    )

    assert result == f"Error: relation_type must be one of: {', '.join(RELATION_TYPES)}."
    assert not spy.calls


@pytest.mark.parametrize("empty", [None, [], "", "[]"], ids=["none", "empty-list", "empty-string", "empty-json"])
def test_a_relation_without_related_ids_is_refused(empty, registered, spy):
    result = registered["workitem_relation"].fn(
        action="create", project_id="p", workitem_id="w", relation_type="blocked_by", related_workitem_ids=empty
    )

    assert result == "Error: action 'create' requires: related_workitem_ids."
    assert not spy.calls


# --- members, projects, stickies: the CE-only corners --------------------------------------


@pytest.mark.parametrize(("role", "number"), [("admin", 20), ("member", 15), ("guest", 5)])
def test_adding_a_member_posts_the_role_as_a_number(role, number, registered, spy):
    registered["member"].fn(action="add_to_project", project_id="p-1", user_id="u-1", role=role)

    call = spy.only()
    assert str(call) == "POST workspaces/acme/projects/p-1/members/"
    assert call.data == {"member": "u-1", "role": number}


def test_an_unknown_project_role_is_refused(registered, spy):
    result = registered["member"].fn(action="add_to_project", project_id="p-1", user_id="u-1", role="owner")

    assert result == "Error: role must be one of: admin, member, guest."
    assert not spy.calls


def test_the_member_listings_default_to_a_full_page(registered, spy):
    from plane_mcp.tools.member import DEFAULT_PER_PAGE

    registered["member"].fn(action="list_workspace")
    registered["member"].fn(action="list_project", project_id="p-1")

    first, second = spy.calls
    assert (str(first), first.params) == ("GET workspaces/acme/members-lite/", {"per_page": DEFAULT_PER_PAGE})
    assert (str(second), second.params) == (
        "GET workspaces/acme/projects/p-1/project-members-lite/",
        {"per_page": DEFAULT_PER_PAGE},
    )


def test_a_member_page_followed_by_its_cursor_keeps_the_size_it_started_with(registered, spy):
    """Not the default: Plane finds the page from this request's per_page, so 100 here would skip members."""
    registered["member"].fn(action="list_project", project_id="p-1", cursor="50:1:0")

    assert spy.only().params == {"cursor": "50:1:0", "per_page": 50}


def test_a_project_summary_reads_the_summary_route(registered, spy):
    spy.on("GET", r"summary/$", {"members": 3})

    result = registered["project"].fn(action="summary", project_id="p-1")

    call = spy.only()
    assert str(call) == "GET workspaces/acme/projects/p-1/summary/"
    assert call.params is None
    assert result == {"members": 3}


def test_a_project_summary_can_ask_for_some_counts(registered, spy):
    registered["project"].fn(action="summary", project_id="p-1", fields="members, states")

    assert spy.only().params == {"fields": "members,states"}


def test_a_project_summary_refuses_a_count_it_does_not_have(registered, spy):
    result = registered["project"].fn(action="summary", project_id="p-1", fields="members,widgets")

    assert result.startswith("Error: fields does not take: widgets. It takes: members, states")
    assert not spy.calls


def test_an_unrecognised_timezone_is_refused(registered, spy):
    result = registered["project"].fn(action="update", project_id="p-1", timezone="Mars/Olympus")

    assert result == "Error: 'Mars/Olympus' is not a recognised timezone."
    assert not spy.calls


@pytest.mark.parametrize(
    ("given", "stored"),
    [
        ({"description": "Line one\nLine two"}, "<p>Line one<br/>Line two</p>"),
        ({"description": "a < b & c"}, "<p>a &lt; b &amp; c</p>"),
        ({"description_html": "<h1>Hi</h1>", "description": "ignored"}, "<h1>Hi</h1>"),
    ],
    ids=["newline", "escaped", "html-wins"],
)
@pytest.mark.parametrize("action", ["create", "update"])
def test_a_sticky_with_plain_text_is_stored_as_html(action, given, stored, registered, spy):
    registered["sticky"].fn(action=action, sticky_id="s-1", **given)

    call = spy.only()
    expected = "POST workspaces/acme/stickies/" if action == "create" else "PATCH workspaces/acme/stickies/s-1/"
    assert str(call) == expected
    assert call.data == {"description_html": stored}


def test_a_sticky_without_a_description_stores_none(registered, spy):
    registered["sticky"].fn(action="create", name="Reminder")

    assert spy.only().data == {"name": "Reminder"}


def test_stickies_are_searched_by_query(registered, spy):
    registered["sticky"].fn(action="list", query="standup", per_page=5)

    call = spy.only()
    assert str(call) == "GET workspaces/acme/stickies/"
    assert call.params == {"per_page": 5, "query": "standup"}


# --- intake ----------------------------------------------------------------------------


def test_an_intake_update_always_goes_through_the_update_call(registered, spy):
    registered["intake"].fn(action="update", project_id="p", workitem_id="w", status=1)

    call = spy.only()
    assert str(call) == "PATCH workspaces/acme/projects/p/intake-issues/w/"
    assert call.data == {"status": 1, "snoozed_till": None}


def test_an_intake_status_of_declined_is_sent_not_dropped(registered, spy):
    """-2 and -1 are real statuses; only None means unset."""
    registered["intake"].fn(action="update", project_id="p", workitem_id="w", status=-2)

    assert spy.only().data == {"status": -2, "snoozed_till": None}


def test_editing_an_intake_items_source_needs_no_status(registered, spy):
    registered["intake"].fn(action="update", project_id="p", workitem_id="w", source="email", source_email="a@b.c")

    assert spy.only().data == {"source": "email", "source_email": "a@b.c"}


@pytest.mark.parametrize(
    ("arguments", "error"),
    [
        ({"status": 0}, "Error: snoozed_till is required when status=0 (snoozed)."),
        ({"status": 2}, "Error: duplicate_to is required when status=2 (duplicate)."),
        ({}, "Error: action 'update' requires: status (or a source field to edit)."),
    ],
    ids=["snoozed", "duplicate", "nothing"],
)
def test_an_intake_update_names_what_its_status_needs(arguments, error, registered, spy):
    result = registered["intake"].fn(action="update", project_id="p", workitem_id="w", **arguments)

    assert result == error
    assert not spy.calls


def test_an_intake_item_is_created_with_the_work_item_nested(registered, spy):
    registered["intake"].fn(action="create", project_id="p", name="Bug", priority="high")

    call = spy.only()
    assert str(call) == "POST workspaces/acme/projects/p/intake-issues/"
    assert call.data == {"issue": {"name": "Bug", "priority": "high"}}


# --- cycles ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("end_date", "edits"),
    [
        ("2099-01-01T00:00:00+05:30", True),  # still running -- end it first
        ("2000-01-01T00:00:00+05:30", False),  # long over
    ],
)
def test_archive_only_ends_a_cycle_that_is_still_running(end_date, edits, registered, spy):
    """A cycle that has already ended cannot be edited, so archiving one must not try.

    `end_date` carries a time, so comparing it to a bare `YYYY-MM-DD` read every
    same-day cycle as ending in the future and always attempted the edit.
    """
    spy.on("GET", r"cycles/c/$", {"id": "c", "start_date": "1999-01-01T00:00:00+05:30", "end_date": end_date})
    registered["cycle"].fn(action="archive", project_id="p", cycle_id="c")

    assert (f"PATCH {CYCLE}" in spy.sent) is edits, spy.sent
    assert f"POST {CYCLE}archive/" in spy.sent


def test_archive_does_not_edit_a_cycle_completed_today(registered, spy):
    """The reported failure: complete then archive could never succeed."""
    today = datetime.date.today().isoformat()
    spy.on("GET", r"cycles/c/$", {"id": "c", "end_date": f"{today}T00:00:00+05:30"})
    registered["cycle"].fn(action="archive", project_id="p", cycle_id="c")

    assert f"PATCH {CYCLE}" not in spy.sent, "edited a cycle the API had already closed"
    assert f"POST {CYCLE}archive/" in spy.sent


def _sent_instant(call) -> datetime.datetime:
    """The end_date an update carried, parsed back; it must be a timezone-aware instant."""
    instant = datetime.datetime.fromisoformat(call.data["end_date"])
    assert instant.tzinfo is not None, "a bare date reads as midnight in the project's timezone"
    return instant


RUNNING_CYCLE = {"id": "c", "start_date": "2020-01-01T00:00:00+00:00", "end_date": "2099-01-01T00:00:00+00:00"}

# A cycle that has not begun: one that starts later, and a draft, which has no dates at all.
NOT_STARTED = [
    {"id": "c", "start_date": "2098-01-01T00:00:00+00:00", "end_date": "2099-01-01T00:00:00+00:00"},
    {"id": "c", "start_date": None, "end_date": None},
]


def test_completing_a_cycle_ends_it_at_the_current_instant(registered, spy):
    spy.on("GET", r"cycles/c/$", RUNNING_CYCLE)
    before = datetime.datetime.now(datetime.UTC).replace(microsecond=0)
    registered["cycle"].fn(action="complete", project_id="p", cycle_id="c")
    after = datetime.datetime.now(datetime.UTC)

    assert spy.sent == [f"GET {CYCLE}", f"PATCH {CYCLE}"]
    call = spy.calls[1]
    assert before <= _sent_instant(call) <= after
    assert call.data.keys() == {"end_date"}


@pytest.mark.parametrize("cycle", NOT_STARTED, ids=["starts-later", "no-dates"])
@pytest.mark.parametrize("action", ["complete", "archive"])
def test_a_cycle_that_has_not_started_is_not_ended(action, cycle, registered, spy):
    """Plane would accept the end date, and then refuse every later edit to the cycle.

    A cycle ended before it starts counts as completed, so its dates could never
    be put right again.
    """
    spy.on("GET", r"cycles/c/$", cycle)

    result = registered["cycle"].fn(action=action, project_id="p", cycle_id="c")

    assert spy.sent == [f"GET {CYCLE}"], "the cycle was changed"
    assert result.startswith("Error: this cycle has ") and "update" in result and "delete" in result


def test_archiving_a_running_cycle_ends_it_now_and_then_archives_it(registered, spy):
    spy.on("GET", r"cycles/c/$", RUNNING_CYCLE)
    before = datetime.datetime.now(datetime.UTC).replace(microsecond=0)
    registered["cycle"].fn(action="archive", project_id="p", cycle_id="c")
    after = datetime.datetime.now(datetime.UTC)

    assert spy.sent == [f"GET {CYCLE}", f"PATCH {CYCLE}", f"POST {CYCLE}archive/"]
    assert spy.calls[1].data.keys() == {"end_date"}
    assert before <= _sent_instant(spy.calls[1]) <= after


def test_archiving_an_ended_cycle_makes_no_edit(registered, spy):
    spy.on("GET", r"cycles/c/$", {"id": "c", "end_date": "2000-01-01T00:00:00+00:00"})
    registered["cycle"].fn(action="archive", project_id="p", cycle_id="c")

    assert spy.sent == [f"GET {CYCLE}", f"POST {CYCLE}archive/"]


@pytest.mark.parametrize(
    ("end_date", "running"),
    [
        ("2026-10-30T23:00:00+00:00", True),  # later today
        ("2026-10-30T23:00:00-08:00", True),  # today locally, tomorrow in UTC
        ("2026-10-30T01:00:00+00:00", False),  # earlier today
        ("2026-10-30T07:00:00+05:30", False),  # earlier today, other offset
        ("2026-10-31T00:00:00+00:00", True),  # tomorrow
        ("2026-10-29T23:00:00+00:00", False),  # yesterday
        ("2026-10-30", False),  # date only: midnight UTC, already past
        ("2026-10-30T23:00:00", True),  # no offset: read as UTC
        (None, True),  # open-ended
    ],
)
def test_still_running_compares_instants_not_dates(end_date, running, monkeypatch):
    """A cycle ending at 23:00 today is still running at 02:00; Plane will not archive it until it ends."""
    from plane_mcp.tools import cycle

    class FrozenDatetime(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.datetime(2026, 10, 30, 2, 0, tzinfo=datetime.UTC).astimezone(tz)

    monkeypatch.setattr(cycle, "datetime", FrozenDatetime)

    assert cycle._still_running(end_date) is running


def test_a_cycle_needs_both_dates_or_neither(registered, spy):
    result = registered["cycle"].fn(action="create", project_id="p", name="Sprint", start_date="2026-01-01")

    assert result == "Error: action 'create' takes both start_date and end_date, or neither."
    assert not spy.calls


def test_an_unknown_cycle_view_is_refused(registered, spy):
    result = registered["cycle"].fn(action="list", project_id="p", cycle_view="someday")

    assert isinstance(result, str) and result.startswith("Error: cycle_view must be one of:")
    assert not spy.calls


def test_the_current_cycle_view_may_answer_a_bare_list(registered, spy):
    spy.on("GET", r"projects/p/cycles/$", [{"id": "c-1"}])

    result = registered["cycle"].fn(action="list", project_id="p", cycle_view="current")

    call = spy.only()
    assert str(call) == "GET workspaces/acme/projects/p/cycles/"
    assert call.params == {"cycle_view": "current", "per_page": 100}
    assert result == {"results": [{"id": "c-1"}]}


def test_archived_cycles_are_listed_from_their_own_route(registered, spy):
    registered["cycle"].fn(action="list", project_id="p", archived=True, per_page=5)

    call = spy.only()
    assert str(call) == "GET workspaces/acme/projects/p/archived-cycles/"
    assert call.params == {"per_page": 5}


@pytest.mark.parametrize("field", ["assignee", "label"])
def test_manage_accepts_several_ids_at_once(field, registered, spy):
    """Adding three assignees was one call per id, with no tool that took a list."""
    spy.on("GET", r"work-items/w/$", {"id": "w", "assignees": ["existing"], "labels": ["existing"]})
    key = "add_user_id" if field == "assignee" else "add_label_id"
    registered["workitem"].fn(**{"action": f"manage_{field}", "project_id": "p", "workitem_id": "w", key: '["a", "b"]'})

    column = "assignees" if field == "assignee" else "labels"
    assert spy.sent == [f"GET {WORKITEMS}w/", f"PATCH {WORKITEMS}w/"]
    assert spy.calls[-1].data == {column: ["existing", "a", "b"]}


def test_manage_applies_removals_before_additions(registered, spy):
    spy.on("GET", r"work-items/w/$", {"id": "w", "assignees": ["x", "y"]})

    registered["workitem"].fn(
        action="manage_assignee", project_id="p", workitem_id="w", add_user_id="z", remove_user_id="x"
    )

    assert str(spy.calls[-1]) == f"PATCH {WORKITEMS}w/"
    assert spy.calls[-1].data == {"assignees": ["y", "z"]}


# A link's title is the text Plane shows instead of the raw URL. The API took it;
# only this surface dropped it, so a link could never be labelled.


def test_a_link_is_created_with_the_title_it_was_given(registered, spy):
    registered["workitem_link"].fn(
        action="create", project_id="p", workitem_id="w", url="https://example.com/spec", title="Design spec"
    )

    call = spy.only()
    assert str(call) == f"POST {WORKITEMS}w/links/"
    assert call.data == {"url": "https://example.com/spec", "title": "Design spec"}


def test_a_link_created_without_a_title_sends_none(registered, spy):
    """Omitted means Plane shows the URL; an empty string would be a title of nothing."""
    registered["workitem_link"].fn(action="create", project_id="p", workitem_id="w", url="https://example.com")

    assert spy.only().data == {"url": "https://example.com"}


def test_a_link_can_be_renamed_without_resending_its_url(registered, spy):
    """Plane patches links partially, so a rename touches the title alone."""
    registered["workitem_link"].fn(action="update", project_id="p", workitem_id="w", link_id="l", title="Design spec")

    call = spy.only()
    assert str(call) == f"PATCH {WORKITEMS}w/links/l/"
    assert call.data == {"title": "Design spec"}


def test_a_link_update_with_neither_field_is_refused_before_plane_sees_it(registered, spy):
    """It would be an empty patch that reports success and changes nothing."""
    result = registered["workitem_link"].fn(action="update", project_id="p", workitem_id="w", link_id="l")

    assert result == "Error: action 'update' requires: url or title."
    assert not spy.calls


def _update_sent(spy):
    """The body of the one PATCH a work item update sent."""
    call = spy.only()
    assert str(call) == f"PATCH {WORKITEMS}w/"
    return call.data


@pytest.mark.parametrize("field", ["start_date", "target_date", "parent"])
def test_a_field_set_to_null_is_cleared(field, registered, spy):
    registered["workitem"].fn(action="update", project_id="p", workitem_id="w", **{field: None})

    assert _update_sent(spy) == {field: None}


@pytest.mark.parametrize("spelled", ["null", "NULL", "None", " null "])
@pytest.mark.parametrize("field", ["start_date", "target_date", "parent"])
def test_a_null_sent_as_text_is_cleared(field, spelled, registered, spy):
    """A client that stringifies every argument sends "null". Forwarded as text it
    fails Plane's UUID/date check and nothing is cleared."""
    registered["workitem"].fn(action="update", project_id="p", workitem_id="w", **{field: spelled})

    assert _update_sent(spy) == {field: None}


def test_setting_a_parent_still_sends_its_id(registered, spy):
    registered["workitem"].fn(action="update", project_id="p", workitem_id="w", parent="uuid-1")

    assert _update_sent(spy) == {"parent": "uuid-1"}


def test_an_update_sends_only_what_it_was_given(registered, spy):
    """A rename must not carry the other fields as nulls: Plane would clear every
    date and the priority."""
    registered["workitem"].fn(action="update", project_id="p", workitem_id="w", name="Renamed")

    assert _update_sent(spy) == {"name": "Renamed"}


def test_clearing_one_date_leaves_the_other_alone(registered, spy):
    registered["workitem"].fn(
        action="update", project_id="p", workitem_id="w", start_date="2026-01-01", target_date=None
    )

    assert _update_sent(spy) == {"start_date": "2026-01-01", "target_date": None}


def test_a_parent_left_at_its_default_is_not_sent(registered, spy):
    registered["workitem"].fn(action="update", project_id="p", workitem_id="w", name="x", parent="")

    assert "parent" not in _update_sent(spy)


def test_a_date_left_at_its_default_is_not_sent(registered, spy):
    """A client padding from the schema sends "" -- that chose nothing, so it clears nothing."""
    registered["workitem"].fn(action="update", project_id="p", workitem_id="w", name="x", target_date="")

    assert "target_date" not in _update_sent(spy)


@pytest.mark.parametrize(
    ("sent", "arrives"),
    [("", ""), (None, None), ("2026-01-01", "2026-01-01")],
    ids=["padded-default", "json-null", "date"],
)
def test_argument_repair_keeps_the_default_distinct_from_null(sent, arrives, registered):
    """The repair middleware turns "" into None for a field that is not a string.
    A date accepts strings, so "" must reach the tool as "" -- or a padded default
    would arrive as null and clear the date."""
    for field in ("target_date", "parent"):
        repaired, _ = coerce_arguments({field: sent}, registered["workitem"].parameters)

        assert repaired[field] == arrives


@pytest.fixture
def bound_workspace(monkeypatch):
    """The workspace the connection claims, without a request context to read it from."""
    from plane_mcp.tools import workspace

    bound = {"slug": "acme", "connected_via": "environment"}
    monkeypatch.setattr(workspace, "current_workspace", lambda: bound)
    return bound


def test_retrieving_the_workspace_checks_it_with_plane(registered, spy, bound_workspace):
    """The slug is only what the connection claimed; one small read proves it."""
    assert registered["workspace"].fn(action="retrieve") == bound_workspace

    call = spy.only()
    assert str(call) == "GET workspaces/acme/projects-lite/"
    assert call.params == {"per_page": 1}


@pytest.mark.parametrize("status", [401, 403, 404])
def test_a_workspace_the_key_cannot_use_is_not_reported_as_connected(status, registered, spy, bound_workspace):
    spy.on("GET", r"projects-lite/$", {"detail": "no"}, status=status)

    result = registered["workspace"].fn(action="retrieve")

    assert result.startswith("Error: this connection's API key cannot use workspace 'acme'")
    assert str(status) in result


def test_plane_failing_is_not_reported_as_no_access(registered, spy, bound_workspace):
    spy.on("GET", r"projects-lite/$", {"detail": "down"}, status=502)

    with pytest.raises(HttpError) as raised:
        registered["workspace"].fn(action="retrieve")

    assert raised.value.status_code == 502


@pytest.mark.parametrize("tool_name", [pytest.param(name, id=name) for name in sorted(NAMES)])
def test_no_description_warns_about_a_failure_the_caller_cannot_avoid(tool_name, registered):
    """Naming a failure mode in a description buys a pre-flight probe on every run.

    Plane's own refusal arrives only when it applies and says what it is, so it is
    cheaper than a sentence that makes the agent check first.
    """
    forbidden = ("returns an error", "is not enabled", "not enabled", "must be enabled")
    offenders = [phrase for phrase in forbidden if phrase in registered[tool_name].description.lower()]
    assert not offenders, (
        f"{tool_name}: description predicts a refusal instead of letting the API report it: {offenders}"
    )


def test_a_search_reaches_the_search_route_with_its_query(registered, spy):
    spy.on("GET", r"work-items/search/$", {"issues": [{"name": "Fix login"}]})

    result = registered["workitem"].fn(action="search", query="login")

    call = spy.only()
    assert str(call) == "GET workspaces/acme/work-items/search/"
    assert call.params == {"search": "login"}
    assert result == {"issues": [{"name": "Fix login"}]}


def test_a_search_can_be_kept_to_one_project_and_given_a_limit(registered, spy):
    registered["workitem"].fn(action="search", query="login", project_id="p-1", limit=50)

    assert spy.only().params == {"search": "login", "project_id": "p-1", "limit": 50}


@pytest.mark.parametrize(
    ("action", "named"),
    [
        ("manage_assignee", "add_user_id or remove_user_id"),
        ("manage_label", "add_label_id or remove_label_id"),
    ],
)
def test_managing_with_neither_side_names_the_parameters_that_exist(action, named, registered, spy):
    """The message has to name parameters the tool takes, or the retry fails the same way."""
    result = registered["workitem"].fn(action=action, project_id="p", workitem_id="w")

    assert result == f"Error: action '{action}' requires: {named}."
    assert not spy.calls
    for name in named.split(" or "):
        assert name in registered["workitem"].parameters["properties"]


@pytest.mark.parametrize("include_archived", [False, True])
def test_listing_projects_leaves_archived_ones_out_unless_asked(include_archived, registered, spy):
    registered["project"].fn(action="list", include_archived=include_archived)

    call = spy.only()
    assert str(call) == "GET workspaces/acme/projects-lite/"
    assert call.params["include_archived"] == ("true" if include_archived else "false")


@pytest.mark.parametrize("given", [{"start_date": "2026-01-01"}, {"end_date": "2026-01-31"}])
def test_moving_a_cycle_takes_both_dates(given, registered, spy):
    """Plane reads a pair of dates as project-local days but a lone one as midnight UTC."""
    result = registered["cycle"].fn(action="update", project_id="p", cycle_id="c", **given)

    assert result == "Error: action 'update' takes both start_date and end_date, or neither."
    assert not spy.calls


def test_a_cycle_can_be_renamed_without_its_dates(registered, spy):
    registered["cycle"].fn(action="update", project_id="p", cycle_id="c", name="Sprint 2")

    call = spy.only()
    assert str(call) == f"PATCH {CYCLE}"
    assert call.data == {"name": "Sprint 2"}


@pytest.mark.parametrize(
    ("tool_name", "args", "field"),
    [
        ("label", dict(action="create", project_id="p", name="bug", sort_order=5), "sort_order"),
        ("state", dict(action="create", project_id="p", name="Doing", color="#000000", sequence=5), "sequence"),
        ("workitem", dict(action="create", project_id="p", name="Fix", sort_order=5), "sort_order"),
    ],
    ids=["label", "state", "workitem"],
)
def test_create_does_not_offer_a_position_plane_would_overwrite(tool_name, args, field, resource_modules):
    """Plane places a new record after its siblings whatever position the request carries."""
    module = next(mod for mod in resource_modules if mod.NAME == tool_name)
    create = next(action for action in module.ACTIONS if action.name == "create")
    update = next(action for action in module.ACTIONS if action.name == "update")

    assert field not in create.optional
    assert field in update.optional


PAGE_CAPPED = [
    ("workitem", dict(action="list", project_id="p")),
    ("cycle", dict(action="list_workitems", project_id="p", cycle_id="c")),
    ("cycle", dict(action="list", project_id="p", cycle_view="upcoming")),
    ("module", dict(action="list_workitems", project_id="p", module_id="m")),
    ("intake", dict(action="list", project_id="p")),
]


@pytest.mark.parametrize(("tool_name", "args"), PAGE_CAPPED, ids=lambda v: v if isinstance(v, str) else v["action"])
def test_a_page_larger_than_the_api_allows_is_refused_in_words(tool_name, args, registered, spy):
    result = registered[tool_name].fn(**args, per_page=101)

    assert result == "Error: per_page is between 1 and 100 for this action; follow next_cursor for more."
    assert not spy.calls


@pytest.mark.parametrize(("tool_name", "args"), PAGE_CAPPED, ids=lambda v: v if isinstance(v, str) else v["action"])
def test_the_largest_page_the_api_allows_is_sent(tool_name, args, registered, spy):
    registered[tool_name].fn(**args, per_page=100)

    call = spy.only()
    assert call.method == "GET"
    assert call.params["per_page"] == 100


@pytest.mark.parametrize(("tool_name", "args"), PAGE_CAPPED, ids=lambda v: v if isinstance(v, str) else v["action"])
def test_a_capped_list_never_gets_a_cursor_it_would_refuse(tool_name, args, registered, spy):
    """Left to Plane, a first page is 1000 and its cursor says so; following that cursor would then be refused."""
    registered[tool_name].fn(**args)
    registered[tool_name].fn(**args, cursor="100:1:0")

    first, following = spy.calls
    assert first.params["per_page"] == 100
    assert (following.params["cursor"], following.params["per_page"]) == ("100:1:0", 100)


def test_an_external_id_lookup_carries_expand_and_fields(registered, spy):
    spy.on("GET", r"projects/p-1/work-items/$", {"id": "w-1"})

    registered["workitem"].fn(
        action="list",
        project_id="p-1",
        external_id="ext-1",
        external_source="github",
        expand="assignees",
        fields="id,assignees",
    )

    assert spy.only().params == {
        "external_id": "ext-1",
        "external_source": "github",
        "expand": "assignees",
        "fields": "id,assignees",
    }


@pytest.mark.parametrize(
    ("args", "path"),
    [
        (dict(action="retrieve", project_id="p", workitem_id="w"), f"{WORKITEMS}w/"),
        (dict(action="retrieve_by_identifier", workitem_identifier="ENG-1"), "workspaces/acme/work-items/ENG-1/"),
    ],
    ids=["retrieve", "retrieve_by_identifier"],
)
def test_a_work_item_asked_for_by_field_claims_nothing_about_the_rest(args, path, registered, spy):
    """An answer without assignees or labels must not read as "has none"."""
    spy.on("GET", r"work-items/", {"id": "w", "name": "Fix login"})

    assert registered["workitem"].fn(**args, fields="id,name") == {"id": "w", "name": "Fix login"}
    assert registered["workitem"].fn(**args) == {"id": "w", "name": "Fix login"}

    asked_with_fields, asked_plain = spy.calls
    assert str(asked_with_fields) == str(asked_plain) == f"GET {path}"
    assert asked_with_fields.params == {"fields": "id,name"}
    assert asked_plain.params is None


@pytest.mark.parametrize(
    "args",
    [
        {"action": "retrieve", "project_id": "p", "workitem_id": "w"},
        {"action": "retrieve_by_identifier", "workitem_identifier": "ENG-12"},
        {"action": "list", "project_id": "p", "external_id": "ext-1", "external_source": "github"},
    ],
    ids=["retrieve", "by-identifier", "by-external-id"],
)
def test_one_work_item_is_asked_for_without_the_spaces_in_expand_and_fields(args, registered, spy):
    """Plane splits on "," and matches each piece exactly: " project" expands nothing, " name" selects nothing."""
    spy.on("GET", r"work-items/", {"id": "w", "name": "Fix login"})

    registered["workitem"].fn(**args, expand="state, project", fields="id, name")

    params = spy.only().params
    assert (params["expand"], params["fields"]) == ("state,project", "id,name")


@pytest.mark.parametrize("identifier", ["../x-1", "a/b-2", "a?b-3", "EN G-4", "a%2fb-5"])
def test_an_identifier_whose_project_reads_as_a_path_is_refused(identifier, registered, spy):
    result = registered["workitem"].fn(action="retrieve_by_identifier", workitem_identifier=identifier)

    assert result.startswith("Error: invalid work item identifier")
    assert not spy.calls


@pytest.mark.parametrize("status", [-2, -1, 1])
def test_a_decision_other_than_snoozing_ends_the_snooze(status, registered, spy):
    """Plane keeps the old date otherwise, and hides the item from list and retrieve once it passes."""
    registered["intake"].fn(action="update", project_id="p", workitem_id="w", status=status)

    assert spy.only().data == {"status": status, "snoozed_till": None}


def test_snoozing_sends_its_date_and_a_source_edit_leaves_the_snooze_alone(registered, spy):
    registered["intake"].fn(
        action="update", project_id="p", workitem_id="w", status=0, snoozed_till="2031-01-05T00:00:00Z"
    )
    registered["intake"].fn(action="update", project_id="p", workitem_id="w", source="email")

    assert [call.data for call in spy.calls] == [
        {"status": 0, "snoozed_till": "2031-01-05T00:00:00Z"},
        {"source": "email"},
    ]


STATES = "workspaces/acme/projects/p/states/"


def test_the_default_state_is_not_unset_without_a_replacement(registered, spy):
    """Plane accepts it and leaves the project with no default, which then fails an intake accept."""
    spy.on("GET", r"states/s/$", {"id": "s", "default": True})

    result = registered["state"].fn(action="update", project_id="p", state_id="s", default=False)

    assert result.startswith("Error: this is the project's default state")
    assert "default=true" in result
    assert spy.sent == [f"GET {STATES}s/"]


def test_default_false_on_a_state_that_is_not_the_default_is_sent(registered, spy):
    spy.on("GET", r"states/s/$", {"id": "s", "default": False})

    registered["state"].fn(action="update", project_id="p", state_id="s", default=False, name="Later")

    assert spy.sent == [f"GET {STATES}s/", f"PATCH {STATES}s/"]
    assert spy.calls[-1].data == {"name": "Later", "default": False}


@pytest.mark.parametrize("changes", [{"default": True}, {"name": "Later"}], ids=["made-default", "renamed"])
def test_a_state_update_that_unsets_nothing_reads_nothing_first(changes, registered, spy):
    registered["state"].fn(action="update", project_id="p", state_id="s", **changes)

    assert spy.sent == [f"PATCH {STATES}s/"]


MODULE = "workspaces/acme/projects/p/modules/m/"
PROJECT_MEMBERS = "workspaces/acme/projects/p/project-members/"
ADA = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
BOB = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"


@pytest.mark.parametrize("action", ["create", "update"])
def test_a_module_member_from_outside_the_project_is_refused_before_anything_is_written(action, registered, spy):
    """Plane drops the id without saying so, and an update has removed the old members by then."""
    spy.on("GET", r"project-members/$", [{"id": ADA}])
    target = {"name": "Checkout"} if action == "create" else {"module_id": "m"}

    result = registered["module"].fn(action=action, project_id="p", members=[ADA, BOB], **target)

    assert result.startswith(f"Error: {BOB} cannot be a module member")
    assert ADA not in result
    assert spy.sent == [f"GET {PROJECT_MEMBERS}"]


def test_module_members_of_the_project_are_written_however_their_ids_are_cased(registered, spy):
    spy.on("GET", r"project-members/$", [{"id": ADA}, {"id": BOB}])

    registered["module"].fn(action="update", project_id="p", module_id="m", members=[ADA.upper(), BOB])

    assert spy.sent == [f"GET {PROJECT_MEMBERS}", f"PATCH {MODULE}"]
    assert spy.calls[-1].data == {"members": [ADA.upper(), BOB]}


def test_clearing_a_modules_members_looks_nobody_up(registered, spy):
    registered["module"].fn(action="update", project_id="p", module_id="m", members=[])

    assert spy.only().data == {"members": []}


@pytest.mark.parametrize("blank", [[""], [" "], [","]], ids=repr)
def test_module_members_that_name_nobody_are_refused_not_sent_as_a_clear(blank, registered, spy):
    with pytest.raises(ValueError, match="members has an entry with no id in it"):
        registered["module"].fn(action="update", project_id="p", module_id="m", members=blank)

    assert spy.calls == []


@pytest.mark.parametrize(
    ("stored", "sent", "named"),
    [
        ({"start_date": "2031-03-01", "target_date": None}, {"target_date": "2031-02-01"}, "target_date 2031-02-01"),
        ({"start_date": None, "target_date": "2031-02-01"}, {"start_date": "2031-03-01"}, "start_date 2031-03-01"),
    ],
    ids=["target-before-start", "start-after-target"],
)
def test_one_module_date_is_checked_against_the_one_already_stored(stored, sent, named, registered, spy):
    """Plane compares the two only when a request carries both."""
    spy.on("GET", r"modules/m/$", {"id": "m", **stored})

    result = registered["module"].fn(action="update", project_id="p", module_id="m", **sent)

    assert result.startswith(f"Error: {named} would put the start after the target")
    assert spy.sent == [f"GET {MODULE}"]


@pytest.mark.parametrize(
    "stored",
    [{"start_date": "2031-01-01", "target_date": None}, {"start_date": None, "target_date": None}],
    ids=["start-before-target", "no-other-date"],
)
def test_one_module_date_that_fits_is_written(stored, registered, spy):
    spy.on("GET", r"modules/m/$", {"id": "m", **stored})

    registered["module"].fn(action="update", project_id="p", module_id="m", target_date="2031-02-01")

    assert spy.sent == [f"GET {MODULE}", f"PATCH {MODULE}"]
    assert spy.calls[-1].data == {"target_date": "2031-02-01"}


def test_both_module_dates_together_are_left_to_plane(registered, spy):
    registered["module"].fn(
        action="update", project_id="p", module_id="m", start_date="2031-03-01", target_date="2031-02-01"
    )

    assert spy.sent == [f"PATCH {MODULE}"]


@pytest.mark.parametrize("tool_name", ["cycle", "module"])
def test_an_id_to_remove_given_twice_is_removed_once(tool_name, registered, spy):
    """The second delete of the same id is a 404, which stopped the ids after it from being removed."""
    owner = {"cycle": {"cycle_id": "c"}, "module": {"module_id": "m"}}[tool_name]

    registered[tool_name].fn(action="manage_workitems", project_id="p", remove_ids=["a", "a", "b"], **owner)

    assert [call.path.rsplit("/", 2)[1] for call in spy.calls] == ["a", "b"]
    assert {call.method for call in spy.calls} == {"DELETE"}


@pytest.mark.parametrize("side", ["add_user_id", "remove_user_id"])
def test_managing_assignees_with_an_id_that_names_nobody_writes_nothing(side, registered, spy):
    with pytest.raises(ValueError, match=f"{side} has an entry with no id in it"):
        registered["workitem"].fn(action="manage_assignee", project_id="p", workitem_id="w", **{side: [","]})

    assert spy.calls == []
