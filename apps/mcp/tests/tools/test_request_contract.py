# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Every request each action sends, pinned: method, path, query and body.

The tools spell their own routes, query keys and body fields, so a misspelt key
is not caught by any type: the API ignores a field it does not know and the call
"succeeds" having changed nothing. `request_contract.json` records what each
action sends for its required arguments alone, with every optional argument at
once, and with each optional argument on its own (including the values that
clear a field). This runs the same calls and compares.

A change here is a change to what Plane is asked to do. When it is intended,
rewrite the record and read its diff before committing it:

    UPDATE_REQUEST_CONTRACT=1 uv run pytest tests/tools/test_request_contract.py

Nothing touches the network: `requests.Session.request` is replaced, and the
socket layer refuses to connect.
"""

from __future__ import annotations

import inspect
import json
import os
import re
import socket
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import pytest
import requests

from plane_mcp.attachments import FetchedResponse
from plane_mcp.tools import workitem_attachment
from plane_mcp.tools.registry import RESOURCES

from ._samples import ATTACHMENT_ID, BODY, IMAGE_ASSET_ID, STORAGE_URL, call_args, cases, sample_uuid

RECORD = Path(__file__).with_name("request_contract.json")
UPDATE = bool(os.getenv("UPDATE_REQUEST_CONTRACT"))
BASE = "http://plane.invalid"
API = f"{BASE}/api/v1/"

# A valid value for every optional parameter, so each one's place in the request
# (query key, body key, encoding) is exercised.
OPTIONAL: dict[str, object] = {
    "access": "INTERNAL",
    "add_ids": ["<add-1>", "<add-2>"],
    "add_label_id": ["<add-label>"],
    "add_user_id": ["<add-user>"],
    "archive_in": 3,
    "archived": True,
    "assignees": ["<assignee-1>", "<assignee-2>"],
    "background_color": "#112233",
    "close_in": 2,
    "color": "#EF4444",
    "comment_html": "<p>Hello</p>",
    "cover_image": "https://example.com/cover.png",
    "cursor": "20:1:0",
    "cycle_view": "current",
    "cycles": True,
    "default": False,
    "default_assignee": "<default_assignee>",
    "default_state": "<default_state>",
    "description": "A description",
    "description_html": "<p>Body</p>",
    "description_stripped": "Body",
    "duplicate_to": "<duplicate_to>",
    "emoji": "128512",
    "end_date": "2099-02-01",
    "expand": "assignees,labels",
    "external_id": "ext-1",
    "external_source": "github",
    "fields": "id,name",
    "group": "started",
    "identifier": "ENG",
    "include_archived": True,
    "intakes": False,
    "is_draft": False,
    "labels": ["<label-1>"],
    "lead": "<lead>",
    "limit": 7,
    "members": ["<member-1>"],
    "modules": True,
    "name": "A name",
    "new_cycle_id": "<new_cycle_id>",
    "order_by": "-created_at",
    "owned_by": "<owned_by>",
    "pages": False,
    "parent": "<parent>",
    "per_page": 25,
    "point": 5,
    "priority": "high",
    "project_lead": "<project_lead>",
    "query": "login bug",
    "related_workitem_ids": ["<rel-1>"],
    "remove_ids": ["<rm-1>"],
    "remove_label_id": ["<rm-label>"],
    "remove_user_id": ["<rm-user>"],
    "sequence": 0.0,
    "snoozed_till": "2099-03-01T00:00:00Z",
    "sort_order": 1.5,
    "source": "in-app",
    "source_email": "reporter@example.com",
    "start_date": "2099-01-01",
    "state": "<state>",
    "target_date": "2099-04-01",
    "timezone": "UTC",
    "title": "A title",
    "url": "https://example.com/spec",
    "views": True,
    "workitem_identifier": "ENG-42",
}
# Where one parameter name means different things per tool.
OPTIONAL_PER_TOOL: dict[tuple[str, str], object] = {
    ("intake", "status"): 1,
    ("module", "status"): "in-progress",
}

# The value that clears a nullable parameter of each kind; None is tried as well.
CLEARING = {"str": "", "bool": False, "int": 0, "float": 0.0, "list[str]": []}

_PLACEHOLDER = re.compile(r"<([\w-]+)>")
_NOW = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(\+00:00|Z)")
# Ids appear in the record by name, not as the UUIDs the calls are made with.
_NAMED: dict[str, str] = {ATTACHMENT_ID: "<attachment_id>", IMAGE_ASSET_ID: "<asset_id>"}


def _real(value):
    """`value` with each `<name>` placeholder swapped for the UUID a route needs."""
    if isinstance(value, list):
        return [_real(item) for item in value]
    if isinstance(value, str) and (found := _PLACEHOLDER.fullmatch(value)):
        uuid = sample_uuid(found.group(1))
        _NAMED[uuid] = value
        return uuid
    return value


def _named(text: str) -> str:
    """`text` with sample UUIDs put back as their names and the current time as `<now>`."""
    for uuid, name in _NAMED.items():
        text = text.replace(uuid, name)
    return _NOW.sub("<now>", text)


def _optional(tool_name: str, param: str):
    if (tool_name, param) in OPTIONAL_PER_TOOL:
        return OPTIONAL_PER_TOOL[(tool_name, param)]
    if param.endswith("_id") and param not in OPTIONAL:
        return f"<{param}>"
    return OPTIONAL[param]


def _clearing(annotation) -> list:
    text = str(annotation)
    if "None" not in text:
        return []
    kind = text.replace("| None", "").strip()
    return [CLEARING[kind], None] if kind in CLEARING else [None]


def _variants(mod, action, tool) -> dict[str, dict]:
    """The argument sets an action is recorded with, by label."""
    accepted = inspect.signature(tool.fn).parameters
    base = call_args(mod, action, tool, real_ids=True)
    for name, value in base.items():
        if sample_uuid(name) in (value if isinstance(value, list) else [value]):
            _NAMED[sample_uuid(name)] = f"<{name}>"
    extras = {p: _real(_optional(mod.NAME, p)) for p in action.optional if p in accepted}
    variants = {"required": base, "all": {**base, **extras}}
    for param, value in extras.items():
        variants[f"+{param}"] = {**base, param: value}
        for cleared in _clearing(accepted[param].annotation):
            variants[f"+{param}={cleared!r}"] = {**base, param: cleared}
    return variants


def _answer(method: str, url: str) -> requests.Response:
    """The reply to one request: a permissive record, with what the file routes need to go on."""
    path = url.split("?", 1)[0]
    status, body, headers = 200, BODY, {}
    if method == "PATCH" and path.endswith(f"/attachments/{ATTACHMENT_ID}/"):
        status, body = 204, None
    elif method == "GET" and "/attachments/" in path:
        if path.rstrip("/").rsplit("/", 1)[-1] == "attachments":
            body = [{**BODY, "id": ATTACHMENT_ID}]
        else:
            status, body, headers = 302, {}, {"Location": STORAGE_URL}
    elif method == "GET" and path.endswith("/project-members/"):
        body = [{"id": sample_uuid("member-1")}]
    elif method == "POST" and path.endswith("/attachments/"):
        # Presigned form fields the upload must forward to storage.
        body = {**BODY, "upload_data": {"url": STORAGE_URL, "fields": {"key": "uploads/x", "policy": "abc"}}}
    response = requests.Response()
    response.status_code = status
    response.headers["Content-Type"] = "application/json"
    response.headers.update(headers)
    response._content = b"" if body is None else json.dumps(body).encode()
    return response


@pytest.fixture
def sent(monkeypatch):
    """Each request an action sends, as the record spells it."""
    requests_sent: list[dict] = []

    def request(self, method, url, **kwargs):
        method = str(method).upper()
        target = requests.Request(method, str(url), params=kwargs.get("params")).prepare().url
        parts = urlsplit(target)
        where = f"{parts.scheme}://{parts.netloc}{parts.path}"
        entry: dict[str, object] = {"request": f"{method} {where.removeprefix(API)}"}
        if parts.query:
            entry["query"] = dict(sorted(parse_qsl(parts.query, keep_blank_values=True)))
        if kwargs.get("json") is not None:
            entry["json"] = kwargs["json"]
        if kwargs.get("data") is not None:
            entry["form"] = sorted(kwargs["data"])
        if kwargs.get("files") is not None:
            entry["files"] = sorted(kwargs["files"])
        if kwargs.get("allow_redirects") is False:
            entry["follows_redirects"] = False
        requests_sent.append(json.loads(_named(json.dumps(entry))))
        return _answer(method, str(url))

    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to open a network connection")

    monkeypatch.setattr(requests.Session, "request", request)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    return requests_sent


@pytest.fixture(autouse=True)
def _environment(monkeypatch):
    monkeypatch.delenv("PLANE_INTERNAL_BASE_URL", raising=False)
    monkeypatch.setenv("PLANE_BASE_URL", BASE)
    monkeypatch.setenv("PLANE_API_KEY", "test-key")
    monkeypatch.setenv("PLANE_WORKSPACE_SLUG", "acme")
    for var in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(
        workitem_attachment,
        "fetch_validated_get",
        lambda url, max_bytes: FetchedResponse(
            status_code=200,
            headers=requests.structures.CaseInsensitiveDict({"Content-Type": "image/png"}),
            content=b"\x89PNG\r\n\x1a\n",
        ),
    )


def pytest_generate_tests(metafunc):
    if {"mod", "action"} <= set(metafunc.fixturenames):
        metafunc.parametrize(("mod", "action"), list(cases(RESOURCES)))


def _observed(mod, action, tool, sent) -> dict[str, dict]:
    """What the action does for each argument set: the requests it sends, or the error it answers."""
    observed: dict[str, dict] = {}
    for label, arguments in _variants(mod, action, tool).items():
        sent.clear()
        try:
            result = tool.fn(**arguments)
        except Exception:  # noqa: BLE001 -- what an action makes of the canned answer is not the subject here
            result = None
        entry: dict[str, object] = {"requests": list(sent)}
        if isinstance(result, str) and result.startswith("Error:"):
            entry["error"] = result
        observed[label] = entry
    return observed


def _as_text(record: dict[str, dict]) -> str:
    """The record as JSON with one argument set to a line, so a diff shows one case changing."""
    actions = []
    for name in sorted(record):
        cases_ = ",\n".join(
            f"  {json.dumps(label)}: {json.dumps(case, sort_keys=True)}" for label, case in sorted(record[name].items())
        )
        actions.append(f" {json.dumps(name)}: {{\n{cases_}\n }}")
    return "{\n" + ",\n".join(actions) + "\n}\n"


_recorded: dict[str, dict] = json.loads(RECORD.read_text()) if RECORD.exists() else {}
_rewritten: dict[str, dict] = {}


def test_an_action_sends_the_requests_on_record(mod, action, registered, sent):
    name = f"{mod.NAME}.{action.name}"
    observed = _observed(mod, action, registered[mod.NAME], sent)

    if UPDATE:
        _rewritten[name] = observed
        return
    assert name in _recorded, f"{name} has no record: run with UPDATE_REQUEST_CONTRACT=1 and review the diff"
    recorded = _recorded[name]
    for label in sorted(set(recorded) | set(observed)):
        assert observed.get(label) == recorded.get(label), f"{name} [{label}] no longer matches request_contract.json"


def test_the_record_covers_exactly_the_actions_there_are():
    if UPDATE:
        RECORD.write_text(_as_text(_rewritten))
        return
    every = {f"{mod.NAME}.{action.name}" for mod in RESOURCES for action in mod.ACTIONS}

    assert set(_recorded) == every


def test_every_optional_parameter_has_a_sample(registered):
    """A new optional parameter needs a value here, or its place in the request goes unrecorded."""
    absent = []
    for mod in RESOURCES:
        accepted = inspect.signature(registered[mod.NAME].fn).parameters
        for action in mod.ACTIONS:
            for param in action.optional:
                known = param in OPTIONAL or (mod.NAME, param) in OPTIONAL_PER_TOOL or param.endswith("_id")
                if param in accepted and not known:
                    absent.append(f"{mod.NAME}.{action.name}: {param}")

    assert not absent
