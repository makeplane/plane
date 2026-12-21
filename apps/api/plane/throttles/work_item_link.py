# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from rest_framework.throttling import UserRateThrottle


class WorkItemLinkRateThrottle(UserRateThrottle):
    """Caps link creates and edits per user, across the app and the v1 API: each can queue a page crawl."""

    scope = "work_item_link"
    rate = "20/minute"

    def get_cache_key(self, request, view):
        if request.method not in ("POST", "PATCH"):
            return None
        return super().get_cache_key(request, view)
