# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""God mode: the instance ceiling of the role access matrix (role-access-control design, Task 7)."""

import pytest
from rest_framework import status

from plane.billing.tests.conftest import force_instance_admin_login
from plane.db.models import InstanceAccessPolicy
from plane.utils.access_policy import CAPABILITIES, ROLES

URL = "/api/billing/admin/access-policy/"


def _row(rows, capability, role):
    return next(r for r in rows if r["capability"] == capability and r["role"] == role)


@pytest.mark.unit
def test_get_returns_every_capability_for_every_role(client, instance_admin):
    force_instance_admin_login(client, instance_admin)
    response = client.get(URL)
    assert response.status_code == status.HTTP_200_OK
    assert len(response.data["rows"]) == len(CAPABILITIES) * len(ROLES)


@pytest.mark.unit
def test_get_reports_the_baseline_when_nothing_is_stored(client, instance_admin):
    force_instance_admin_login(client, instance_admin)
    rows = client.get(URL).data["rows"]
    # Baseline: a member cannot delete a work item, an admin can.
    assert _row(rows, "work_item.delete", 15)["allowed"] is False
    assert _row(rows, "work_item.delete", 20)["allowed"] is True
    assert _row(rows, "work_item.delete", 15)["stored"] is False


@pytest.mark.unit
def test_put_stores_a_ceiling_row(client, instance_admin):
    force_instance_admin_login(client, instance_admin)
    body = {"rows": [{"capability": "work_item.delete", "role": 15, "allowed": True}]}
    response = client.put(URL, body, format="json")
    assert response.status_code == status.HTTP_200_OK
    assert InstanceAccessPolicy.objects.get(capability="work_item.delete", role=15).allowed is True
    assert _row(response.data["rows"], "work_item.delete", 15)["allowed"] is True


@pytest.mark.unit
def test_admin_row_cannot_be_disabled(client, instance_admin):
    # Review Focus 1: the admin row stays true, and the refused request stores nothing.
    force_instance_admin_login(client, instance_admin)
    body = {"rows": [{"capability": "work_item.delete", "role": 20, "allowed": False}]}
    response = client.put(URL, body, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not InstanceAccessPolicy.objects.filter(role=20).exists()


@pytest.mark.unit
def test_unknown_capability_is_refused(client, instance_admin):
    force_instance_admin_login(client, instance_admin)
    body = {"rows": [{"capability": "not.a.thing", "role": 15, "allowed": True}]}
    response = client.put(URL, body, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.unit
def test_anonymous_caller_is_refused(client):
    response = client.get(URL)
    assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)
