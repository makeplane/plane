# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The routes Plane's public API really serves, read from its URL patterns.

A stand-in client proves a tool sends the request it means to. It cannot prove
the route exists on this API: a tool calling one that is not mounted passes every
other test and answers 404 in use. This reads `apps/api/plane/api/urls` -- the same files Django
routes from -- so a request can be checked against what is actually mounted.

The files are parsed, not imported: this project does not install Django.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

API_PREFIX = "/api/v1/"

# apps/mcp/tests/tools/_routes.py -> apps/
URLS_DIR = Path(__file__).resolve().parents[3] / "api" / "plane" / "api" / "urls"

_UUID = r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}"
_CONVERTERS = {"uuid": _UUID, "str": r"[^/]+", "int": r"[0-9]+", "slug": r"[-a-zA-Z0-9_]+"}
_PARAMETER = re.compile(r"<(?:(\w+):)?\w+>")

# What a DRF DefaultRouter routes for one registered viewset.
_ROUTER_LIST = frozenset({"GET", "POST"})
_ROUTER_DETAIL = frozenset({"GET", "PUT", "PATCH", "DELETE"})


@dataclass(frozen=True)
class Route:
    pattern: str
    methods: frozenset[str]

    def matches(self, path: str) -> bool:
        return re.fullmatch(_as_regex(self.pattern), path) is not None


def _as_regex(pattern: str) -> str:
    out, last = [], 0
    for found in _PARAMETER.finditer(pattern):
        out.append(re.escape(pattern[last : found.start()]))
        out.append(_CONVERTERS[found.group(1) or "str"])
        last = found.end()
    out.append(re.escape(pattern[last:]))
    return "".join(out)


def _mounted_modules() -> list[str]:
    """The URL modules `urls/__init__.py` includes. A module it leaves out is not served."""
    tree = ast.parse((URLS_DIR / "__init__.py").read_text())
    return [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level == 1]


def _called(node: ast.AST, name: str) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    return (isinstance(func, ast.Name) and func.id == name) or (isinstance(func, ast.Attribute) and func.attr == name)


def _module_routes(module: str) -> list[Route]:
    tree = ast.parse((URLS_DIR / f"{module}.py").read_text())
    # Prefixes handed to a DRF router, which `include(router.urls)` then mounts.
    registered = [node.args[0].value for node in ast.walk(tree) if _called(node, "register")]
    routes: list[Route] = []
    for node in ast.walk(tree):
        if not (_called(node, "path") and isinstance(node.func, ast.Name)):
            continue
        pattern, view = node.args[0].value, node.args[1]
        if _called(view, "include"):
            for prefix in registered:
                routes.append(Route(f"{pattern}{prefix}/", _ROUTER_LIST))
                routes.append(Route(f"{pattern}{prefix}/<str:pk>/", _ROUTER_DETAIL))
            continue
        if not _called(view, "as_view"):
            raise ValueError(f"{module}.py: cannot read the view for {pattern!r}")
        allowed = next((kw.value for kw in view.keywords if kw.arg == "http_method_names"), None)
        if allowed is None:
            raise ValueError(f"{module}.py: {pattern!r} does not declare http_method_names")
        routes.append(Route(pattern, frozenset(name.upper() for name in ast.literal_eval(allowed))))
    return routes


def api_routes() -> list[Route]:
    """Every route mounted under /api/v1/, in the order Django tries them."""
    return [route for module in _mounted_modules() for route in _module_routes(module)]


def refusal(routes: list[Route], method: str, url: str) -> str | None:
    """Why the public API would not serve this request, or None when it would."""
    path = urlsplit(url).path
    if not path.startswith(API_PREFIX):
        return f"{method} {path} is outside {API_PREFIX}"
    relative = path[len(API_PREFIX) :]
    if not relative.endswith("/"):
        return f"{method} {path} has no trailing slash"
    # Django serves the first pattern that matches, whatever methods it allows.
    route = next((candidate for candidate in routes if candidate.matches(relative)), None)
    if route is None:
        return f"{method} {path} matches no route in apps/api/plane/api/urls (404)"
    if method.upper() not in route.methods:
        return f"{method} {path} matches {route.pattern!r}, which allows only {', '.join(sorted(route.methods))} (405)"
    return None
