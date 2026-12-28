# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Shared building blocks for Plane MCP tool surfaces.

Nothing here knows which catalogue is calling it, so a resource package can be
renamed without these having to move with it.

The modules split by *when* they act:

    spec        declaration time -- describe a resource's actions
    runtime     call time -- validate parameters, shape request payloads
    paging      response time -- Plane's pagination envelope
    transforms  listing time -- reshape the advertised catalogue

Names are re-exported here so a resource module needs one import, not four. The
submodules stay importable for callers that want to be explicit.
"""

from __future__ import annotations

from plane_mcp.toolkit.paging import (
    DEFAULT_PER_PAGE,
    WORKITEM_EXPAND,
    WORKITEM_EXPAND_HINT,
    dump_results,
    envelope,
    expand_error,
    per_page_error,
    workitem_page,
)
from plane_mcp.toolkit.runtime import (
    Refused,
    body,
    coerce_list,
    csv,
    ids_of,
    missing,
    needs,
    one_of,
    opt,
    page_params,
    page_size,
    query,
    require,
    rich_text,
)
from plane_mcp.toolkit.spec import (
    Action,
    action_names,
    build_annotations,
    build_description,
)
from plane_mcp.toolkit.transforms import StripOutputSchemas

__all__ = [
    "DEFAULT_PER_PAGE",
    "WORKITEM_EXPAND",
    "WORKITEM_EXPAND_HINT",
    "Action",
    "Refused",
    "StripOutputSchemas",
    "action_names",
    "body",
    "build_annotations",
    "build_description",
    "coerce_list",
    "csv",
    "dump_results",
    "envelope",
    "expand_error",
    "per_page_error",
    "ids_of",
    "missing",
    "needs",
    "one_of",
    "opt",
    "page_params",
    "page_size",
    "query",
    "require",
    "rich_text",
    "workitem_page",
]
