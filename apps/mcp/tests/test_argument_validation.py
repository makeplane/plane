# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Refusing arguments the chosen action has no use for.

One flat schema per tool cannot express which action wants what, so an argument
meant for a different action validates cleanly and is then silently dropped. The
observed failure: `workitem count` asked with a project id and a filter under the
wrong parameter name answered for the whole workspace, in the shape of a correct
answer to the question that was asked.

Two halves: the rule, exercised directly, and the middleware through a real
server -- its ordering against schema validation is a FastMCP detail, so it is
tested rather than assumed.
"""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest

from plane_mcp.middleware import ValidateActionArguments
from plane_mcp.tools.registry import action_arguments
from tests.tools._fakeapi import FakeAPI


@pytest.fixture(scope="module")
def rejection():
    """The rejection message for a call, or None when the call is acceptable."""
    return ValidateActionArguments().rejection


@pytest.fixture(scope="module")
def listed_tools():
    """Tool name -> the input schema the client actually sees."""
    from fastmcp import FastMCP

    from plane_mcp.tools import register_tools

    mcp = FastMCP("test")
    register_tools(mcp)
    tools = asyncio.new_event_loop().run_until_complete(mcp.list_tools())
    return {tool.name: tool.parameters for tool in tools}


# --- the rule ----------------------------------------------------------------


def test_an_argument_the_action_does_not_take_is_named(rejection):
    message = rejection("workitem", {"action": "list", "query": "urgent"})
    assert message and "does not take: query" in message


def test_the_rejection_lists_what_the_action_does_take(rejection):
    """A refusal that does not say what to send instead just costs another turn."""
    message = rejection("workitem", {"action": "list", "query": "urgent"})
    for accepted in action_arguments()["workitem"]["list"]:
        assert accepted in message


def test_every_stray_argument_is_named_at_once(rejection):
    """Naming one at a time would cost a round trip per mistake."""
    message = rejection("workitem", {"action": "list", "query": "x", "name": "y"})
    assert message and "name, query" in message


def test_an_accepted_argument_passes(rejection):
    assert rejection("workitem", {"action": "search", "query": "urgent", "limit": 5}) is None


def test_project_id_is_accepted_on_list(rejection):
    """list scopes to a project, so the parameter that surfaced the bug is valid."""
    assert rejection("workitem", {"action": "list", "project_id": "p"}) is None


@pytest.mark.parametrize("value", ["", 0, None, [], {}, False], ids=["str", "int", "none", "list", "dict", "bool"])
def test_an_argument_left_at_its_default_says_nothing_and_is_allowed(rejection, value):
    """Some clients pad a request with every parameter; that is not an instruction."""
    assert rejection("workitem", {"action": "list", "query": value}) is None


def test_action_itself_is_never_stray(rejection):
    assert rejection("workitem", {"action": "list"}) is None


def test_a_call_that_chose_no_action_is_told_which_actions_exist(rejection):
    """The observed failure: three of one weak model's six errored calls omitted
    `action`, and Pydantic's missing_argument answer names the parameter without
    naming a single permitted value -- so the turn buys nothing."""
    message = rejection("project", {"project_id": "p"})
    assert message and "requires an action" in message
    for action in action_arguments()["project"]:
        assert action in message, f"{action} missing from the refusal"


def test_every_resource_names_its_actions_when_none_is_chosen(rejection):
    """A resource left out would answer the one question the caller has with silence."""
    for tool, actions in action_arguments().items():
        if len(actions) == 1:
            continue
        message = rejection(tool, {})
        assert message, f"{tool} refused a call with no action without saying why"
        for action in actions:
            assert action in message, f"{tool} omitted {action}"


def test_a_single_operation_tool_takes_no_action_parameter(rejection):
    """workspace has one action, so a call may leave `action` out: demanding one
    would leave no valid call form. Its arguments are still checked against that
    action."""
    assert rejection("workspace", {}) is None
    assert rejection("workspace", {"action": "retrieve"}) is None
    message = rejection("workspace", {"bogus": 1})
    assert message and "does not take: bogus" in message


def test_a_call_with_no_action_on_an_unknown_tool_is_left_to_the_server(rejection):
    """The missing-action check must not claim tools this server does not own."""
    assert rejection("not_a_tool", {}) is None


def test_an_unknown_action_is_left_to_the_schema(rejection):
    """The Literal reports the permitted set; a second opinion here would only muddle it."""
    assert rejection("workitem", {"action": "lisst", "query": "x"}) is None


def test_an_unknown_tool_is_left_to_the_server(rejection):
    assert rejection("not_a_tool", {"action": "list", "query": "x"}) is None


def test_every_action_of_every_resource_accepts_its_own_declaration(rejection):
    """Whatever an action declares must pass -- a table that rejects it is inverted."""
    for tool, actions in action_arguments().items():
        for action, accepted in actions.items():
            arguments = {"action": action, **dict.fromkeys(accepted, "x")}
            assert rejection(tool, arguments) is None, f"{tool} {action} rejected its own parameters"


# --- a default the client echoes back is not a choice ------------------------


def test_a_call_padded_with_the_schema_defaults_is_never_refused(rejection, listed_tools):
    """A parameter that shipped with a truthy default would be sent on every action
    by a client that fills each parameter from the schema, and each action that
    does not take it would refuse the call. Every action of every tool must survive
    being padded out with its own advertised defaults, because that padding chose
    nothing."""
    for name, schema in listed_tools.items():
        padding = {
            param: prop["default"]
            for param, prop in (schema.get("properties") or {}).items()
            if param != "action" and "default" in prop
        }
        for action in action_arguments()[name]:
            arguments = {"action": action, **padding} if "action" in schema["properties"] else dict(padding)
            assert rejection(name, arguments) is None, f"{name}.{action} refused its own defaults"


def test_no_advertised_parameter_defaults_to_a_value_only_one_action_takes(listed_tools):
    """The stray-argument rule reads a falsy value as "not chosen". A parameter whose
    schema default is truthy is therefore indistinguishable from a deliberate one, so
    it must be acceptable to every action of its tool."""
    accepted = action_arguments()
    for name, schema in listed_tools.items():
        for param, prop in (schema.get("properties") or {}).items():
            if param == "action" or not prop.get("default"):
                continue
            refused = [a for a, takes in accepted[name].items() if param not in takes]
            assert not refused, (
                f"{name}.{param} defaults to {prop['default']!r} but {', '.join(refused)} "
                "would refuse it as a stray argument"
            )


# --- the middleware, through a real server -----------------------------------


def _call(tool: str, arguments: dict) -> tuple[str, FakeAPI]:
    """Call `tool` on a real server with Plane's API replaced by a recording stand-in.

    Returns the text the caller receives and the stand-in, so a test can tell
    whether the call got as far as Plane.
    """
    from fastmcp import Client

    import plane_mcp.server as server_module

    plane = FakeAPI()

    async def run():
        async with Client(server_module.get_stdio_mcp()) as client:
            result = await client.call_tool(tool, arguments, raise_on_error=False)
            return str(result.content[0].text if result.content else "")

    with patch("plane_mcp.tools.workitem.get_plane_client_context", return_value=(plane, "test-ws")):
        try:
            return asyncio.new_event_loop().run_until_complete(run()), plane
        except Exception as exc:  # noqa: BLE001 - the error text is the assertion
            return str(exc), plane


def test_a_stray_argument_never_reaches_plane():
    answer, plane = _call("workitem", {"action": "list", "project_id": "p", "query": "urgent"})
    assert "does not take: query" in answer
    assert plane.calls == []


def test_a_call_with_no_action_never_reaches_plane():
    """The refusal has to replace the schema error, not arrive after a wasted call."""
    answer, plane = _call("workitem", {"project_id": "p"})
    assert "requires an action" in answer
    assert plane.calls == []


def test_a_clean_call_is_not_blocked():
    answer, plane = _call("workitem", {"action": "list", "project_id": "p", "fields": "id"})
    assert "does not take" not in answer
    call = plane.only()
    assert (call.method, call.path) == ("GET", "workspaces/test-ws/projects/p/work-items/")
    assert call.params == {"fields": "id", "per_page": 100}


def test_every_transport_gets_the_check():
    """A transport left behind would validate on stdio and silently drop on HTTP."""
    import plane_mcp.server as server_module

    for factory in (server_module.get_stdio_mcp, server_module.get_header_mcp):
        stack = [type(m).__name__ for m in factory().middleware]
        assert "ValidateActionArguments" in stack, f"{factory.__name__} is missing the check"


@pytest.mark.parametrize(
    ("tool", "arguments", "named"),
    [
        ("workitem", {"action": "retrieve", "project_id": "../../users/me", "workitem_id": "w-1"}, "project_id"),
        ("workitem", {"action": "retrieve", "project_id": "p-1", "workitem_id": "w?per_page=1000"}, "workitem_id"),
        ("label", {"action": "retrieve", "project_id": "p-1", "label_id": "a/b"}, "label_id"),
        ("sticky", {"action": "retrieve", "sticky_id": "a#b"}, "sticky_id"),
        (
            "cycle",
            {"action": "manage_workitems", "project_id": "p", "cycle_id": "c", "remove_ids": ["ok", "../x"]},
            "remove_ids",
        ),
        (
            "cycle",
            {"action": "manage_workitems", "project_id": "p", "cycle_id": "c", "remove_ids": ["ok,../x"]},
            "remove_ids",
        ),
        (
            "workitem",
            {"action": "manage_assignee", "project_id": "p", "workitem_id": "w", "add_user_id": ["%2e%2e"]},
            "add_user_id",
        ),
    ],
    ids=lambda value: value if isinstance(value, str) else "",
)
def test_an_id_that_reads_as_a_path_is_refused(tool, arguments, named, rejection):
    """Ids become URL path segments, so one holding a path would address another resource."""
    message = rejection(tool, arguments)

    assert message is not None and message.startswith(f"Error: {named} is not an id")


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        (
            "workitem",
            {"action": "retrieve", "project_id": "8ba939c2-6926-52f5-9c3b-930bd5c06762", "workitem_id": "w_1"},
        ),
        ("cycle", {"action": "manage_workitems", "project_id": "p", "cycle_id": "c", "add_ids": ["a", "b"]}),
        ("cycle", {"action": "manage_workitems", "project_id": "p", "cycle_id": "c", "add_ids": ["a, b"]}),
        # The caller's own key from another system: any text, and only ever a query value.
        ("workitem", {"action": "list", "project_id": "p", "external_id": "JIRA/ENG-1?x", "external_source": "jira"}),
    ],
    ids=["uuid", "list", "commas", "external_id"],
)
def test_a_real_id_passes(tool, arguments, rejection):
    assert rejection(tool, arguments) is None


A = "11111111-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"


@pytest.mark.anyio
@pytest.mark.parametrize("spelled", [f'["{A}","{B}"]', f"{A},{B}", [f"{A},{B}"], [A, B], A], ids=repr)
async def test_an_id_list_passes_the_id_check_however_it_was_spelled(spelled, monkeypatch):
    """Through the whole stack: the list is parsed before its ids are checked, not after."""
    from fastmcp import Client

    from plane_mcp.server import get_stdio_mcp

    monkeypatch.setenv("PLANE_BASE_URL", "http://plane.invalid")
    plane = FakeAPI()
    with patch("plane_mcp.tools.cycle.get_plane_client_context", return_value=(plane, "acme")):
        async with Client(get_stdio_mcp()) as client:
            result = await client.call_tool(
                "cycle",
                {"action": "manage_workitems", "project_id": A, "cycle_id": B, "add_ids": spelled},
                raise_on_error=False,
            )

    # The action answers nothing on success, so a refusal is the only text there could be.
    assert not result.content, result.content
    call = plane.only()
    assert (call.method, call.path) == ("POST", f"workspaces/acme/projects/{A}/cycles/{B}/cycle-issues/")
    assert call.data == {"issues": [A] if spelled == A else [A, B]}


def test_a_call_refused_before_it_runs_is_an_error_result_and_is_logged_without_what_was_sent(caplog):
    """The refusal quotes the argument, which is the caller's text: it goes to the caller, not the log."""
    from fastmcp import Client

    import plane_mcp.server as server_module

    async def run():
        async with Client(server_module.get_stdio_mcp()) as client:
            return await client.call_tool_mcp("workitem", {"action": "list", "project_id": "../SENT"})

    result = asyncio.new_event_loop().run_until_complete(run())

    assert result.isError is True
    assert "project_id is not an id: '../SENT'" in result.content[0].text
    assert "refused a workitem call" in caplog.text
    assert "SENT" not in caplog.text
