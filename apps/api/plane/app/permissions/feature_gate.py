# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Refuses calls to a feature the workspace's plan does not include.

A view states ``feature_flag``; ``initial()`` of the base views calls this after
authentication and the permission classes have run. By default only writing is
refused, so data made while the feature was on stays readable and can still be
deleted. A view whose whole feature is reading sets ``feature_flag_methods``.
A missing or inactive flag allows everything.
"""

from rest_framework.exceptions import APIException

from plane.billing.services.entitlements import feature_gate_rejection

from .workspace_access import workspace_named_by

WRITE_METHODS = ("POST", "PUT", "PATCH")
ALL_METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE")


class FeatureNotInPlan(APIException):
    """403 with ``{"error": ..., "code": "feature_not_in_plan"}``."""

    status_code = 403


def feature_gate_refusal(view, request, kwargs) -> dict | None:
    """The refusal body when this call must be refused, otherwise None."""
    code = getattr(view, "feature_flag", None)
    if code is None or request.method not in getattr(view, "feature_flag_methods", WRITE_METHODS):
        return None

    workspace = workspace_named_by(kwargs)
    return feature_gate_rejection(workspace, code)
