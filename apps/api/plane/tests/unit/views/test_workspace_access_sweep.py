# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Every URL that names a workspace passes through the access gate, or says why it does not."""

import re

import pytest
from django.urls import URLPattern, URLResolver, get_resolver
from rest_framework.routers import APIRootView

from plane.api.views.base import BaseAPIView as PublicBaseAPIView
from plane.api.views.base import BaseViewSet as PublicBaseViewSet
from plane.app.views.base import BaseAPIView, BaseViewSet
from plane.license.api.views.base import BaseAPIView as LicenseBaseAPIView
from plane.space.views.base import BaseAPIView as SpaceBaseAPIView
from plane.space.views.base import BaseViewSet as SpaceBaseViewSet

GATED_BASES = (
    BaseAPIView,
    BaseViewSet,
    PublicBaseAPIView,
    PublicBaseViewSet,
    LicenseBaseAPIView,
    SpaceBaseAPIView,
    SpaceBaseViewSet,
)
# DRF's router index: it lists the routes and returns no workspace data.
NO_DATA_VIEWS = (APIRootView,)


def _walk(patterns, prefix=""):
    for entry in patterns:
        route = prefix + str(entry.pattern)
        if isinstance(entry, URLResolver):
            yield from _walk(entry.url_patterns, route)
        elif isinstance(entry, URLPattern):
            yield route, entry


def _names_a_workspace(route):
    # Matches <slug>, <str:slug>, <slug:workspace_slug> and similar converter forms.
    return re.search(r"<(\w+:)?(slug|workspace_slug|anchor|workspace_id)>", route) is not None


def _unguarded_workspace_routes():
    failing = []
    for route, entry in _walk(get_resolver().url_patterns):
        if not _names_a_workspace(route):
            continue
        view_class = getattr(entry.callback, "cls", None)
        if view_class is not None and issubclass(view_class, GATED_BASES):
            continue
        if view_class is not None and issubclass(view_class, NO_DATA_VIEWS):
            continue
        if view_class is not None and getattr(view_class, "workspace_access_exempt", False) is True:
            continue
        failing.append(f"{route} -> {getattr(view_class, '__name__', entry.callback.__name__)}")
    return sorted(failing)


@pytest.mark.unit
def test_every_workspace_route_is_gated_or_exempt():
    assert _unguarded_workspace_routes() == []


@pytest.mark.unit
def test_the_sweep_finds_workspace_routes_at_all():
    # Guards against the sweep silently checking nothing if the resolver walk breaks.
    workspace_routes = [route for route, _ in _walk(get_resolver().url_patterns) if _names_a_workspace(route)]
    assert len(workspace_routes) > 50
