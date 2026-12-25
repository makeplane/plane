# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Tools reach Projia through its own API, in process, as the user.

Permissions, validation, activity history and notifications are therefore exactly those of the
web app; nothing here decides who may do what."""

# Python imports
import json
from urllib.parse import urlencode

# Django imports
from django.conf import settings
from django.urls import resolve

# Third party imports
from crum import impersonate
from rest_framework.test import APIRequestFactory, force_authenticate

# Module imports
from plane.events.context import event_context


class ToolError(Exception):
    """A refusal or a mistake the model should be told about."""


def _host() -> str:
    for host in settings.ALLOWED_HOSTS:
        if host and "*" not in host and not host.startswith("."):
            return host
    return "localhost"


def call_api(user, method: str, path: str, *, params=None, data=None):
    """Returns the response body of a 2xx answer, else raises ``ToolError``."""
    url = f"{path}?{urlencode(params)}" if params else path
    factory = APIRequestFactory()
    extra = {"HTTP_HOST": _host()}
    if data is not None:
        extra.update(data=json.dumps(data), content_type="application/json")
    request = getattr(factory, method.lower())(url, **extra)
    force_authenticate(request, user=user)
    match = resolve(path)
    with impersonate(user), event_context(origin="assistant", actor_type="USER", actor_id=user.id):
        response = match.func(request, *match.args, **match.kwargs)
    body = getattr(response, "data", None)
    if response.status_code >= 400:
        raise ToolError(_reason(response.status_code, body))
    return body


def _reason(status: int, body) -> str:
    if status in (401, 403):
        return "You do not have permission to do this."
    if status == 404:
        return "Not found, or you have no access to it."
    if body:
        return f"Refused ({status}): {json.dumps(body, ensure_ascii=False, default=str)[:400]}"
    return f"Refused ({status})."
