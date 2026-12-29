# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from rest_framework.throttling import SimpleRateThrottle


class WorkspaceInviteUserRateThrottle(SimpleRateThrottle):
    """Caps workspace invitation requests per user, whatever the workspace."""

    scope = "workspace_invite_user"

    def get_cache_key(self, request, view):
        if request.method != "POST" or not request.user.is_authenticated:
            return None
        return f"throttle_workspace_invite_user_{request.user.pk}"
