# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from rest_framework.throttling import UserRateThrottle


class ExportRateThrottle(UserRateThrottle):
    """Caps the exports a user can queue, across the endpoints that use it."""

    scope = "export"
    rate = "5/minute"

    def get_cache_key(self, request, view):
        # The export history is read from the same endpoint
        if request.method != "POST":
            return None
        return super().get_cache_key(request, view)
