# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Call-time parameter validation and payload shaping.

Validation failures are returned as strings rather than raised, and a string is
all a tool returns for one: registration (`tools/__init__.py`) hands it to the
caller as an MCP tool execution error. That is the model's self-correction
channel, so the message must name exactly what to supply.

Nothing here knows about a particular tool surface: these take values in and
give request-shaped values back, so any surface can use them.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from html import escape
from typing import Any


class Refused(ValueError):
    """A call refused from where the refusal cannot be returned.

    A tool returns its refusals. A helper several levels down, whose answer is a
    value, cannot: it raises this, with the sentence the caller is to read, and
    registration reports it exactly as it reports a returned one.
    """


def missing(action: str, *names: str) -> str:
    return f"Error: action '{action}' requires: {', '.join(names)}."


def needs(action: str, **supplied: Any) -> str | None:
    """Error naming only the absent parameters among those given, else None.

    The shared-condition form -- `if not a or not b: return missing(action, "a",
    "b")` -- blames both whenever either is absent, so a caller that supplied `a`
    is told to send it again. Pass the values instead of the names and the
    message narrows itself:

        if error := needs(action, name=name, owned_by=owned_by):
            return error

    Takes the parameters the caller names, unlike `require`, which reads them
    from the action declaration. Use this in a guard shared by several actions,
    where the declaration for any one of them is the wrong list.
    """
    absent = [name for name, value in supplied.items() if not value]
    return missing(action, *absent) if absent else None


def require(actions: Any, action: str, **supplied: Any) -> str | None:
    """Check an action's declared required params up front, from the declaration.

    Most resources guard inline, sharing a prefix check between actions. Use this
    where validation has to happen before anything else -- a resource that makes a
    preflight call should not spend it on a request that was never going to work.
    """
    declared = next((a.requires for a in actions if a.name == action), ())
    absent = [name for name in declared if not supplied.get(name)]
    return missing(action, *absent) if absent else None


def one_of(name: str, value: Any, allowed: Sequence[str], hint: str = "") -> str | None:
    """Error naming the permitted values, or None when `value` is valid or unset."""
    if not value or value in allowed:
        return None
    message = f"Error: {name} must be one of: {', '.join(allowed)}."
    return f"{message} {hint}" if hint else message


def opt(value: Any) -> Any:
    """Normalise a sentinel default ("" / 0) back to None, which `body` and `query` leave out."""
    return value if value not in ("", 0) else None


def rich_text(html: str, plain: str) -> str | None:
    """The HTML for a rich-text field, promoting plain text when no HTML was given."""
    if html:
        return html
    if plain:
        return "<p>" + escape(plain).replace("\n", "<br/>") + "</p>"
    return None


def coerce_list(value: Any, *, name: str = "", split: bool = True) -> list[Any] | None:
    """Accept a JSON-encoded string where a list is expected.

    Models routinely send '["uuid"]' for a list parameter. Absorbing it here
    removes a failure class that is not worth surfacing to the caller.

    `split` decides what a bare comma means: a separator in an id list, ordinary
    punctuation in free text. Pass `split=False` for anything a person typed, or
    the default value "Hello, world" is silently stored as two values.

    An id list is also checked, because what it turns into is written as it
    stands. `[""]` or `","` names nothing, and read as an empty list it would
    clear the field: only `[]` says that, so an entry with no id in it raises
    Refused, with `name` saying which parameter. An id given twice is kept once.
    """
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.startswith("["):
            try:
                parsed = json.loads(text)
            except ValueError:
                return [text]
            value = parsed if isinstance(parsed, list) else [parsed]
        else:
            value = [text]
    elif not isinstance(value, list):
        return [value]
    if not split:
        return value
    ids: list[Any] = []
    for item in value:
        # A client that sends "a,b" for a list parameter has it wrapped into ["a,b"] on the way in.
        parts = _comma_parts(item) if isinstance(item, str) else [item]
        if not parts:
            subject = name or "a list"
            raise Refused(f"Error: {subject} has an entry with no id in it. Send the ids, or [] to clear {subject}.")
        ids += [part for part in parts if part not in ids]
    return ids


def _comma_parts(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


def page_size(cursor: str = "", per_page: int = 0, default: int = 0) -> int:
    """The page size to send with a list request; 0 leaves it to the API.

    Plane finds a page by multiplying the page number in the cursor by the
    per_page of the request that carries it, and takes 1000 when per_page is
    left out. A cursor ("<page size>:<page>:<is previous>") followed without
    the size it was issued for therefore lands on other records: the second
    page of a walk in fifties would start at record 1000. So a cursor brings its
    own size unless the caller names one, and `default` applies only to a first
    page.
    """
    if per_page:
        return per_page
    size = cursor.partition(":")[0]
    if size.isascii() and size.isdecimal() and int(size) > 0:
        return int(size)
    return default


def csv(value: str = "") -> str:
    """A comma-separated list as Plane reads one: names only, nothing around the commas.

    Plane splits `expand` and `fields` on "," and matches each piece exactly, so
    "state, project" expands state alone and "id, name" returns ids alone.
    """
    return ",".join(_comma_parts(value))


def page_params(cursor: str = "", per_page: int = 0, **extra: Any) -> dict[str, Any] | None:
    """Query parameters for a list: the cursor and page size, plus any filters.

    Unset values ("" / 0 / None / False) are dropped, so a flag is sent only when
    it is on. None when nothing is set. A cursor sent alone carries the page size
    it was issued for (see page_size).
    """
    params: dict[str, Any] = {}
    if cursor:
        params["cursor"] = cursor
    if per_page := page_size(cursor, per_page):
        params["per_page"] = per_page
    params.update({k: v for k, v in extra.items() if v not in ("", 0, None, False)})
    return params or None


def query(**values: Any) -> dict[str, Any] | None:
    """Query parameters for a request, dropping unset values ("" / 0 / None / False).

    None when nothing was supplied, so the API keeps its own defaults.
    """
    supplied = {k: v for k, v in values.items() if v not in ("", 0, None)}
    return supplied or None


def body(**fields: Any) -> dict[str, Any]:
    """A JSON request body holding only the fields that were given.

    None means "not supplied" and is left out, so an update changes nothing it
    was not asked to. To send an explicit null -- clearing a field -- add it to
    the result yourself.
    """
    return {name: value for name, value in fields.items() if value is not None}


def ids_of(items: Any) -> list[str]:
    """Extract ids from a field that may hold bare id strings or expanded records."""
    out: list[str] = []
    for item in items or []:
        value = item if isinstance(item, str) else (item.get("id") if isinstance(item, dict) else None)
        if value:
            out.append(str(value))
    return out
