# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""What the logging middleware records about a call before the call is validated."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from plane_mcp.middleware import UNKNOWN, PlaneLoggingMiddleware


def _operation(name, arguments, method="tools/call"):
    context = SimpleNamespace(method=method, message=SimpleNamespace(name=name, arguments=arguments))
    return PlaneLoggingMiddleware(include_payloads=False)._operation(context)


def test_a_real_tool_and_action_are_recorded():
    assert _operation("workspace", {"action": "retrieve"}) == {"tool": "workspace", "action": "retrieve"}


def test_a_call_without_an_action_records_the_tool_alone():
    assert _operation("workspace", {}) == {"tool": "workspace"}


@pytest.mark.parametrize("action", ["text the caller wrote", "", ["retrieve"], {"a": 1}, 7])
def test_an_action_the_tool_does_not_have_is_not_recorded_as_sent(action):
    """The record is written before validation, and with payload logging off."""
    assert _operation("workspace", {"action": action}) == {"tool": "workspace", "action": UNKNOWN}


@pytest.mark.parametrize("name", ["text the caller wrote", "", None])
def test_a_tool_the_server_does_not_have_is_not_recorded_as_sent(name):
    assert _operation(name, {"action": "retrieve"}) == {"tool": UNKNOWN}


def test_arguments_that_are_not_an_object_record_the_tool_alone():
    assert _operation("workspace", None) == {"tool": "workspace"}


def test_other_methods_record_nothing():
    assert _operation("workspace", {"action": "retrieve"}, method="tools/list") == {}
