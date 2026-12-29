# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Pagination envelopes for Plane list endpoints.

Several resources list work items -- workitem, cycle and module -- and all of
them must return the same envelope shape and accept the same parameters. Keeping
that here is what makes them consistent.
"""

from __future__ import annotations

from typing import Any

from plane_mcp.toolkit.runtime import csv, page_size, query


def dump_results(items: Any, fields: str | None) -> list[Any]:
    """A page's records, honouring `fields` as a sparse fieldset."""
    requested = {name.strip() for name in fields.split(",")} - {""} if fields else None
    if not requested:
        return list(items or [])
    return [
        {name: value for name, value in item.items() if name in requested} if isinstance(item, dict) else item
        for item in items or []
    ]


ENVELOPE_FIELDS = (
    "total_count",
    "count",
    "next_cursor",
    "prev_cursor",
    "next_page_results",
    "prev_page_results",
)


def envelope(response: Any, fields: str | None = None) -> dict[str, Any]:
    """Keep the full pagination envelope so paging stays discoverable.

    An action that takes a `cursor` must return one. Handing back only
    `response.results` lets a caller page in but never page on, and makes a
    truncated first page look like the whole set.

    A few Plane responses carry `results` and nothing else. Those are refused
    rather than defaulted to None: a null `next_cursor` reads as "last page",
    which is the same lie by another route.
    """
    absent = [name for name in ENVELOPE_FIELDS if not isinstance(response, dict) or name not in response]
    if absent:
        raise TypeError(
            f"The response has no {', '.join(absent)}, so it cannot be enveloped: "
            "this endpoint does not paginate. Return its results directly, and leave cursor and "
            "per_page out of the action's optional params."
        )
    return {
        "results": dump_results(response.get("results"), fields),
        **{name: response[name] for name in ENVELOPE_FIELDS},
    }


# The largest page a list action asks for; more is read by following next_cursor.
MAX_PER_PAGE = 100

# The first page when the caller names no size, on a list that caps per_page. Plane's
# own default is 1000 records, ten times what an explicit per_page may ask for here,
# and its cursor would then carry a size this server refuses to send back.
DEFAULT_PER_PAGE = MAX_PER_PAGE


def per_page_error(per_page: int) -> str | None:
    """Error for a page size outside 1..MAX_PER_PAGE, or None when it is in range."""
    if 0 <= per_page <= MAX_PER_PAGE:
        return None
    return f"Error: per_page is between 1 and {MAX_PER_PAGE} for this action; follow next_cursor for more."


# What `expand` may name on a work item. The API can expand more (created_by,
# updated_by, parent, workspace, estimate_point); these four are the ones offered.
WORKITEM_EXPAND = ("assignees", "labels", "state", "project")

WORKITEM_EXPAND_HINT = f"expand takes a comma-separated subset of: {', '.join(WORKITEM_EXPAND)}."


def expand_error(expand: str) -> str | None:
    """Error naming what `expand` may hold, or None when every entry is allowed."""
    stray = [name for name in (part.strip() for part in expand.split(",")) if name and name not in WORKITEM_EXPAND]
    if not stray:
        return None
    return f"Error: expand does not take: {', '.join(stray)}. It takes: {', '.join(WORKITEM_EXPAND)}."


def workitem_page(
    client: Any,
    endpoint: str,
    *,
    order_by: str = "",
    cursor: str = "",
    per_page: int = 0,
    expand: str = "",
    fields: str = "",
) -> dict[str, Any] | str:
    """One page of the work items `endpoint` lists, such as a cycle's or a module's."""
    per_page = page_size(cursor, per_page, DEFAULT_PER_PAGE)
    if error := expand_error(expand) or per_page_error(per_page):
        return error
    response = client.get(
        endpoint,
        params=query(order_by=order_by, per_page=per_page, cursor=cursor, expand=csv(expand), fields=csv(fields)),
    )
    return envelope(response, fields or None)
