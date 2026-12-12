# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from rest_framework.throttling import SimpleRateThrottle


class AssetRateThrottle(SimpleRateThrottle):
    scope = "asset_id"

    def get_cache_key(self, request, view):
        asset_id = view.kwargs.get("asset_id")
        if not asset_id or not request.user.is_authenticated:
            return None
        # Per user, so one caller cannot exhaust the quota for everyone else
        return f"throttle_asset_{request.user.pk}_{asset_id}"


class AssetUserRateThrottle(SimpleRateThrottle):
    """Caps asset upload-slot / copy requests per user, whatever the asset."""

    scope = "asset_user"

    def get_cache_key(self, request, view):
        if request.method != "POST" or not request.user.is_authenticated:
            return None
        return f"throttle_asset_user_{request.user.pk}"
