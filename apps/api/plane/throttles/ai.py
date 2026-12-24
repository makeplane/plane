# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from rest_framework.throttling import UserRateThrottle


class AIAssistantRateThrottle(UserRateThrottle):
    """Caps AI assistant requests per user, across the workspace and project routes."""

    scope = "ai_assistant"
