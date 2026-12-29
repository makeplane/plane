# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Sample arguments for driving every action of every tool.

Shared by the tests that run each action once: the dispatch smoke test, the
guard and pagination sweeps, and the route check. Each builds a call from an
action's declared required parameters, so a new action is covered the moment it
is declared.
"""

from __future__ import annotations

import inspect
import uuid

import pytest

# Values that satisfy a parameter well enough to reach the API call. Enum-valued
# parameters need a member of their own vocabulary; the rest take a plausible id.
SAMPLES: dict[str, object] = {
    "relation_type": "blocked_by",
    "role": "member",
    "workitem_identifier": "ENG-42",
    "color": "#EF4444",
    "url": "https://example.com/spec",
}

# Actions that require *one of* several optional parameters -- a condition the
# declaration cannot express, so the case is spelled out here.
CONDITIONAL: dict[tuple[str, str], dict[str, object]] = {
    ("workitem_link", "update"): {"title": "Renamed"},
    ("cycle", "manage_workitems"): {"add_ids": "id-1"},
    ("module", "manage_workitems"): {"add_ids": "id-1"},
    ("workitem", "manage_assignee"): {"add_user_id": "id-1"},
    ("workitem", "manage_label"): {"add_label_id": "id-1"},
    ("intake", "update"): {"status": 1},
}

# Actions that need populated remote state or an outbound HTTP fetch to get past
# their own preconditions. Covered by tests/tools/test_attachments.py and test_description_image.py.
NEEDS_FIXTURE: set[tuple[str, str]] = {
    ("workitem_attachment", "read"),
    ("workitem_attachment", "download_url"),
    ("workitem_attachment", "upload_from_url"),
    ("workitem", "read_description_image"),  # needs an image in the description and an outbound fetch
}

# The one id the route test's work item embeds as an image, so that
# `workitem read_description_image` finds the asset it is asked for.
IMAGE_ASSET_ID = "0b1f6d1e-6f0e-4f0a-9d63-2f3c1f6f2a11"

# Parameters that end in _id but are not Plane record ids.
_NOT_RECORD_IDS = {"external_id"}


def sample_uuid(name: str) -> str:
    """A stable, distinct UUID for each parameter name."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"plane-mcp-test/{name}"))


STORAGE_URL = "http://storage.invalid/files/diagram.png"
# The id `workitem_attachment` actions are given, so the attachment the list answers is the one asked for.
ATTACHMENT_ID = sample_uuid("attachment_id")

# One permissive answer for every route: the pagination envelope, plus the fields
# a tool reads off an answer to get to its next request. Whether the shape suits a
# given action is for that action's own tests.
BODY = {
    "id": "00000000-0000-4000-8000-000000000001",
    "name": "Sample",
    "identifier": "ENG",
    "color": "#EF4444",
    "url": "https://example.com/spec",
    "project": "00000000-0000-4000-8000-000000000002",
    "workspace": "00000000-0000-4000-8000-000000000003",
    "owned_by": "00000000-0000-4000-8000-000000000004",
    "owner": "00000000-0000-4000-8000-000000000004",
    "asset": "00000000-0000-4000-8000-000000000005",
    "asset_id": ATTACHMENT_ID,
    "asset_url": STORAGE_URL,
    "asset_name": "diagram.png",
    "asset_type": "image/png",
    "end_date": "2099-01-01T00:00:00Z",
    "start_date": "2020-01-01T00:00:00Z",
    "description_html": f'<p>Steps</p><image-component src="{IMAGE_ASSET_ID}"></image-component>',
    "attributes": {"name": "diagram.png", "type": "image/png", "size": 8},
    "upload_data": {"url": STORAGE_URL, "fields": {}},
    "attachment": {
        "id": ATTACHMENT_ID,
        "asset": ATTACHMENT_ID,
        "attributes": {"name": "diagram.png", "type": "image/png"},
    },
    "issues": [],
    "results": [],
    "total_count": 0,
    "count": 0,
    "next_cursor": "",
    "prev_cursor": "",
    "next_page_results": False,
    "prev_page_results": False,
}


def _value(mod_name: str, param: str, annotation: type, *, real_ids: bool = False) -> object:
    """A sample for one parameter. `real_ids` swaps placeholder ids for UUIDs,
    which a route with a `<uuid:...>` segment needs to match."""
    if real_ids and param == "asset_id":
        return IMAGE_ASSET_ID
    if real_ids and param.endswith("_id") and param not in _NOT_RECORD_IDS:
        return sample_uuid(param)
    sample = SAMPLES.get(param)
    if isinstance(sample, dict):
        sample = sample.get(mod_name)
    if sample is not None:
        return sample
    if annotation is bool or annotation == "bool":
        return True
    if annotation is int or annotation == "int":
        return 3
    if annotation is float or annotation == "float":
        return 1.0
    return f"{param}-value"


def call_args(mod, action, tool, *, real_ids: bool = False) -> dict[str, object]:
    """The arguments that satisfy everything `action` declares it requires."""
    signature = inspect.signature(tool.fn)
    args: dict[str, object] = {}
    if "action" in signature.parameters:
        args["action"] = action.name
    for param in action.requires:
        annotation = signature.parameters[param].annotation
        args[param] = _value(mod.NAME, param, annotation, real_ids=real_ids)
    for param, value in CONDITIONAL.get((mod.NAME, action.name), {}).items():
        args[param] = sample_uuid(param) if real_ids and value == "id-1" else value
    return args


def cases(mods):
    """One pytest param per action of every module, in catalogue order."""
    for mod in mods:
        for action in mod.ACTIONS:
            yield pytest.param(mod, action, id=f"{mod.NAME}.{action.name}")
