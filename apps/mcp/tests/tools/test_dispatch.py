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

import inspect

import pytest

from plane_mcp.client import HttpError
from plane_mcp.toolkit.spec import action_names
from plane_mcp.tools.registry import RESOURCES

from ._samples import NEEDS_FIXTURE, call_args, cases

NAMES = [mod.NAME for mod in RESOURCES]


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


def test_action_literal_covers_every_declared_action(mod, action, registered):
    tool = registered[mod.NAME]
    enum = tool.parameters["properties"].get("action", {}).get("enum")
    if enum is None:
        assert len(mod.ACTIONS) == 1
        return
    assert action.name in enum
    assert tuple(enum) == action_names(mod.ACTIONS)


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


@pytest.mark.parametrize("include_archived", [False, True])
def test_listing_projects_leaves_archived_ones_out_unless_asked(include_archived, registered, spy):
    registered["project"].fn(action="list", include_archived=include_archived)

    call = spy.only()
    assert str(call) == "GET workspaces/acme/projects-lite/"
    assert call.params["include_archived"] == ("true" if include_archived else "false")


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
