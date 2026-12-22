# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Refuses API calls to a workspace whose access state is locked.

Called from ``initial()`` of ``BaseAPIView`` and ``BaseViewSet``, after
authentication and the permission classes have run, so an anonymous caller
still gets 401 and never learns from a 403 that the workspace exists.
"""

from rest_framework.exceptions import APIException

from plane.billing.services.access import gate_enabled
from plane.billing.services.entitlements import WORKSPACE_STATE_LOCKED, workspace_access_state
from plane.db.models import Workspace

LOCKED_MESSAGE = "This workspace is locked. Choose a paid plan to continue."


class WorkspaceLocked(APIException):
    """403 with ``{"error_code": "workspace_locked", "error": ...}``."""

    status_code = 403

    def __init__(self, message: str = LOCKED_MESSAGE):
        super().__init__({"error_code": "workspace_locked", "error": message})


def workspace_access_refusal(view, request, kwargs) -> str | None:
    """The refusal message when this call must be refused, otherwise None.

    None when the gate is off, when the view opts out with
    ``workspace_access_exempt``, when the URL names no workspace, or when the
    slug matches no workspace (the view then answers 404 itself).
    """
    if not gate_enabled():
        return None
    if getattr(view, "workspace_access_exempt", False):
        return None

    slug = kwargs.get("slug") or kwargs.get("workspace_slug")
    if not slug:
        return None

    workspace = Workspace.objects.filter(slug=slug).first()
    if workspace is None:
        return None

    if workspace_access_state(workspace) == WORKSPACE_STATE_LOCKED:
        return LOCKED_MESSAGE
    return None
