# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""A stand-in for Plane's API that records each request and answers from memory.

It is the real `PlaneAPI` with only the network replaced: a tool's request still
goes through the genuine URL building, path guard and response handling, so a
test sees the same parsed JSON, None for an empty answer, and `HttpError` for a
status outside 2xx that the tool would see in use.

Whether a recorded route exists on the API is `test_routes.py`'s subject, which
runs every action through the unmodified client.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import requests

from plane_mcp.client import API_PREFIX, PlaneAPI

from ._samples import BODY

BASE = "http://plane.invalid"


@dataclass
class Call:
    """One request a tool sent."""

    method: str
    path: str  # below /api/v1/, with its trailing slash: "workspaces/acme/projects/p/states/"
    params: dict[str, Any] | None = None
    data: Any = None  # the JSON body
    allow_redirects: bool = True

    def __str__(self) -> str:
        return f"{self.method} {self.path}"


@dataclass
class _Answer:
    method: str
    pattern: re.Pattern[str]
    body: Any
    status: int
    headers: dict[str, str]


class FakeAPI(PlaneAPI):
    """Records calls and answers them without a network.

    By default every request is answered 200 with `default` (a permissive record
    that is also an empty page), and a DELETE with 204. `on` sets the answer for
    the requests a test cares about.
    """

    def __init__(self, default: Any = None) -> None:
        super().__init__(base_url=BASE, api_key="test")
        self.calls: list[Call] = []
        self.default: Any = dict(BODY) if default is None else default
        self._answers: list[_Answer] = []

    def on(
        self,
        method: str,
        path: str,
        body: Any = None,
        *,
        status: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Answer `method` requests whose path contains a match for the regex `path`.

        `body` is the JSON to answer with, an exception to raise in place of an
        answer (a network failure), or a function of the Call returning either.
        The most recently set answer wins, so a test can override a fixture's.
        """
        self._answers.insert(0, _Answer(method.upper(), re.compile(path), body, status, headers or {}))

    def only(self) -> Call:
        assert len(self.calls) == 1, f"expected exactly one request, got {self.sent}"
        return self.calls[0]

    @property
    def sent(self) -> list[str]:
        """Every request so far as "METHOD path", in order."""
        return [str(call) for call in self.calls]

    def _send(self, method: str, endpoint: str, **kwargs: Any) -> requests.Response:
        url = self.url(endpoint)  # the real path guard and slash handling
        call = Call(
            method=method,
            path=url[len(f"{BASE}{API_PREFIX}/") :],
            params=dict(kwargs["params"]) if kwargs.get("params") else None,
            data=kwargs.get("json"),
            allow_redirects=kwargs.get("allow_redirects", True),
        )
        self.calls.append(call)
        for answer in self._answers:
            if answer.method == method and answer.pattern.search(call.path):
                body = answer.body(call) if isinstance(answer.body, Callable) else answer.body  # type: ignore[arg-type]
                if isinstance(body, BaseException):
                    raise body
                return _response(answer.status, body, answer.headers)
        if method == "DELETE":
            return _response(204, None)
        return _response(200, self.default)


def _response(status: int, body: Any, headers: dict[str, str] | None = None) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.reason = requests.status_codes._codes.get(status, [""])[0].replace("_", " ").title()
    response.headers["Content-Type"] = "application/json"
    response.headers.update(headers or {})
    response._content = b"" if body is None else json.dumps(body).encode()
    return response
