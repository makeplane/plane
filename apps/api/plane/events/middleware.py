# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Label the events a request causes. Must follow crum's middleware, which knows the user."""

import uuid

from plane.events.context import event_context

ORIGINS = (("/api/v1/", "api"), ("/api/public/", "space"))


class EventContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = next((origin for prefix, origin in ORIGINS if request.path.startswith(prefix)), "ui")
        with event_context(origin=origin, correlation_id=uuid.uuid4()):
            return self.get_response(request)
