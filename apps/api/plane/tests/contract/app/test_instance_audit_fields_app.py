# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""``PATCH /api/instances/`` ignores the audit fields: the server sets them."""

from uuid import uuid4

import pytest
from django.utils import timezone
from rest_framework import status

from plane.db.models import User
from plane.license.models import Instance, InstanceAdmin


@pytest.mark.contract
@pytest.mark.django_db
def test_instance_update_ignores_audit_fields(session_client, create_user):
    instance = Instance.objects.create(
        instance_name="Before", instance_id=uuid4().hex, current_version="1.0.0", last_checked_at=timezone.now()
    )
    InstanceAdmin.objects.create(user=create_user, instance=instance, role=20)
    other_user = User.objects.create(email="other-user@plane.so", username="other_user")

    response = session_client.patch(
        "/api/instances/",
        {"instance_name": "After", "deleted_at": "2026-01-01T00:00:00Z", "created_by": str(other_user.id)},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK, response.data
    saved = Instance.all_objects.get(pk=instance.pk)
    assert saved.instance_name == "After"
    assert saved.deleted_at is None
    assert saved.created_by_id is None
    assert saved.updated_by_id == create_user.id
