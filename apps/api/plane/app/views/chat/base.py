# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Module imports
from plane.app.permissions import WorkspaceUserPermission
from plane.app.permissions.feature_gate import ALL_METHODS
from plane.billing.services.entitlements import CHAT_FLAG_CODE
from plane.db.models import Workspace
from plane.utils.chat import access

from ..base import BaseAPIView


class ChatBaseView(BaseAPIView):
    """A workspace member, in a workspace whose plan has chat. Reading is gated too."""

    permission_classes = (WorkspaceUserPermission,)
    feature_flag = CHAT_FLAG_CODE
    feature_flag_methods = ALL_METHODS

    def workspace(self):
        return Workspace.objects.get(slug=self.kwargs["slug"])

    def conversation(self):
        return access.get_conversation_or_404(self.request.user, self.workspace(), self.kwargs["conversation_id"])
