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
from plane.db.models import DeployBoard, Workspace

LOCKED_MESSAGE = "This workspace is locked. Choose a paid plan to continue."


class WorkspaceLocked(APIException):
    """403 with ``{"error_code": "workspace_locked", "error": ...}``."""

    status_code = 403

    def __init__(self, message: str = LOCKED_MESSAGE):
        super().__init__({"error_code": "workspace_locked", "error": message})


def _workspace_named_by(kwargs):
    """The workspace a URL names: by slug, by a public deploy board's anchor, or by id."""
    slug = kwargs.get("slug") or kwargs.get("workspace_slug")
    if slug:
        return Workspace.objects.filter(slug=slug).first()

    anchor = kwargs.get("anchor")
    if anchor:
        board = DeployBoard.objects.filter(anchor=anchor).select_related("workspace").first()
        return board.workspace if board is not None else None

    workspace_id = kwargs.get("workspace_id")
    if workspace_id:
        return Workspace.objects.filter(id=workspace_id).first()

    return None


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

    workspace = _workspace_named_by(kwargs)
    if workspace is None:
        return None

    if workspace_access_state(workspace) == WORKSPACE_STATE_LOCKED:
        return LOCKED_MESSAGE
    return None
