# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""
The ``error_code`` of a refused workspace invitation tells the web app which
message to show. The other codes are covered with the rule they belong to.
"""

from unittest.mock import patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from plane.db.models import WorkspaceMember, WorkspaceMemberInvite
from plane.tests.factories import UserFactory


@pytest.mark.contract
@pytest.mark.django_db
class TestWorkspaceInvitationRefusals:
    @pytest.mark.parametrize(
        ("email", "role", "error_code"),
        [
            pytest.param("new@plane.so", 20, 4802, id="role-above-own"),
            # The invite forms accept this address
            pytest.param("new@plane..so", 5, 4804, id="invalid-email"),
        ],
    )
    def test_refusal_names_its_reason(self, workspace, email, role, error_code):
        member = UserFactory()
        WorkspaceMember.objects.create(workspace=workspace, member=member, role=15)
        client = APIClient()
        client.force_authenticate(user=member)

        with patch("plane.app.views.workspace.invite.workspace_invitation.delay") as send:
            response = client.post(
                f"/api/workspaces/{workspace.slug}/invitations/",
                {"emails": [{"email": email, "role": role}]},
                format="json",
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data["error_code"] == error_code
        assert not WorkspaceMemberInvite.objects.filter(workspace=workspace).exists()
        send.assert_not_called()
