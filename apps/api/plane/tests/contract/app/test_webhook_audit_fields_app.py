# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""The webhook endpoints set the audit fields and ``is_internal`` on the server, not from the request body."""

import pytest
from rest_framework import status

from plane.db.models import Webhook
from plane.tests.factories import UserFactory


@pytest.fixture
def other_user(db):
    return UserFactory(username="webhook-other-user")


@pytest.mark.contract
@pytest.mark.django_db
class TestWebhookAuditFields:
    def test_patch_keeps_audit_fields(self, session_client, workspace, create_user, other_user):
        webhook = Webhook(workspace=workspace, url="https://example.com/hook")
        webhook.save(created_by_id=create_user.id)

        response = session_client.patch(
            f"/api/workspaces/{workspace.slug}/webhooks/{webhook.id}/",
            {
                "created_by": str(other_user.id),
                "updated_by": str(other_user.id),
                "is_internal": True,
                "is_active": False,
            },
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        webhook.refresh_from_db()
        assert webhook.is_active is False
        assert webhook.created_by_id == create_user.id
        assert webhook.updated_by_id != other_user.id
        assert webhook.is_internal is False

    def test_create_ignores_audit_fields(self, session_client, workspace, other_user, monkeypatch):
        # Skip only the DNS lookup of the webhook host
        monkeypatch.setattr("plane.app.serializers.webhook.validate_url", lambda *a, **k: None)

        response = session_client.post(
            f"/api/workspaces/{workspace.slug}/webhooks/",
            {"url": "https://example.com/hook", "created_by": str(other_user.id), "is_internal": True},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        webhook = Webhook.objects.get(pk=response.json()["id"])
        assert webhook.created_by_id != other_user.id
        assert webhook.is_internal is False
