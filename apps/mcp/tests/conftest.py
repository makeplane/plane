# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Pytest configuration for Plane MCP Server tests."""

import os

# Every test module imports plane_mcp, and the server refuses to guess which
# Plane instance to talk to, so the environment is set before any of them loads.
os.environ.setdefault("PLANE_BASE_URL", "http://plane.invalid")
os.environ.setdefault("PLANE_API_KEY", "test")
os.environ.setdefault("PLANE_WORKSPACE_SLUG", "test")
